# Apple Health 本地 HTTP 契约（v2，待确认）

首发路由前缀为 `/v1/apple-health`，请求和响应使用 UTF-8 JSON。此文件是 v2 初审规格，路由版本和评审稿版本独立。[服务单元](unit-spec.md)定义请求树、渠道校验和归档规则。

## 账户和连接

本地操作者以已激活的 Health Weave Account 启动接收器，获得高熵配对 Bearer 凭证，经私有文件交付给 iOS。服务默认监听回环；iOS 真机连接时可显式监听受信局域网的具体地址。HTTP 传输为明文，服务面向机内和受信局域网。未来的 iOS 客户端按实际地址设置本地网络权限和 ATS 配置。 [Apple 本地网络权限](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy) · [本地 HTTP 与 ATS](https://developer.apple.com/documentation/bundleresources/information-property-list/nsapptransportsecurity/nsallowslocalnetworking)

1. iOS 通过「通过 Apple 登录」取得 `ASAuthorizationAppleIDCredential.user`，它是开发团队作用域内的稳定不透明用户标识。HealthKit 访问仍由 iOS 单独请求授权。账户关联以本地配对确认的 `apple_user_id` 为依据，信任已配对 App 对这个标识的报告。Apple 登录的身份令牌和授权码留在客户端；如将来采用 Apple 服务端身份断言，需按 Apple 的验证协议另行设计。 [Apple 登录身份数据](https://developer.apple.com/documentation/signinwithapple/receiving-a-users-identity-token) · [Apple 服务端身份验证](https://developer.apple.com/documentation/signinwithapple/verifying-a-user) · [HealthKit 授权](https://developer.apple.com/documentation/healthkit/authorizing-access-to-health-data)
2. `GET /accounts` 使用配对凭证查询当前运行实例的全部活跃 Account，只返回选择所需的 ID、显示名和状态。未配对的网络请求返回 `401`。iOS 选择已有 Account，再以同一凭证调用 `POST /account-bindings`。
3. 配对会话建立或恢复一个 Apple 用户与一个活跃 Account 的关联，Apple 身份命名空间由宿主配置。首发在同一运行实例内限制每个 Apple 身份和每个 Account 各有一个活跃 Apple Health 绑定。同一绑定可幂等恢复。相同身份改绑其他 Account、其他身份复用已绑定 Account、或同一会话改变选择时返回冲突。Link 私有存储保存 Apple 身份关联，核心连接用不透明连接引用。账户、绑定或连接停用后，后续上传和重放受到活动状态检查。
4. 每次上传在路径里明确传入所选 Health Weave `account_id`。已绑定的 Bearer 凭证限定到一个 Account 和连接。Engine 从可信本地上下文取得 `actor_account_id`，按 URL 解析目标 Owner，并校验本地调用者、绑定、Owner 与连接归属。URL 中的值必须是实际 Account ID。Bearer 只用于本地导入，随本地服务退出失效。响应及普通日志不披露 Apple 用户标识或凭证。

## 路由

以下路径相对于 `/v1/apple-health`。每个路由都需要配对 Bearer 凭证；账户下的流路由还要求已绑定到对应 Account。

| 方法、路径 | 请求 | 成功响应 |
| --- | --- | --- |
| `GET /accounts` | 无请求体 | `200`，`data.accounts` 为活跃账户列表，`data.bound_account_id` 为本会话当前选中的 ID 或 `null`。 |
| `POST /account-bindings` | JSON 包含 `account_id` 和 `apple_user_id` | `201` 创建，`200` 恢复相同绑定。`data` 包含 `account_id`、`connection_id`、`status: "bound"`。 |
| `GET /capabilities` | 无请求体 | `200`，`data` 包含整数 `api_version: 1`、整数数组 `page_schema_versions: [1]`、字符串 `body_checksum: "md5"`、字符串数组 `resource_kinds` 与 `integrated_type_identifiers`、`limits`。`limits` 包含四个整数 `max_body_bytes`、`max_page_records`、`max_record_bytes`、`max_record_parts`。 |
| `PUT /accounts/{account_id}/streams/{stream_id}/pages/{ordinal}` | [上传页](unit-spec.md#接收协议和隔离)及 `X-Body-MD5` | `200`，已接收且该页关联修订已处理。`202`，已接收且还有分片或待整合工作。两者均返回下文页回执。 |
| `GET /accounts/{account_id}/streams/{stream_id}` | 无请求体 | `200`，`data` 包含 `account_id`、`stream`，可恢复下一上传位置。 |
| `POST /accounts/{account_id}/streams/{stream_id}/abandon` | 无请求体 | `200`，返回同一流状态结构，`stream.state` 为 `abandoned`。已放弃的流可幂等重问，已完成的流返回冲突。 |

`GET /accounts` 成功示例。

```json
{
  "ok": true,
  "data": {
    "accounts": [
      {
        "account_id": "b6d72168-28c6-41af-88ea-fe60629883a8",
        "display_name": "Demo owner",
        "status": "active"
      }
    ],
    "bound_account_id": null
  }
}
```

## 数据体 MD5 校验

`X-Body-MD5` 为完整 HTTP 请求体原始字节的 MD5，编码为 32 个小写十六进制字符。iOS 先序列化请求体，再对将要发送的同一字节串计算摘要，重试使用原字节。包含 `records`、分片或空终页的所有上传都遵守同一规则。校验包含 UTF-8 实际字节和 JSON 空白。每个上传接收单一 `Content-Length`，拒绝压缩编码和有歧义的负载长度。分片重组后仍核对整条记录的 SHA-256，页幂等也使用独立的 SHA-256 和页身份。

服务首先检查路由、凭证、Owner 和字节限额。读取受限原始字节后核对 MD5。摘要缺失、格式无效或不匹配立即返回错误。摘要匹配后加密归档，随后解析、提交完整渠道修订并整合。MD5 用于传输完整性校验，调用权限由配对凭证与 Account 绑定验证。 [RFC 6151](https://www.rfc-editor.org/rfc/rfc6151)

## 页回执和流状态

下例为终页已接收、其中一条渠道修订仍待整合时返回的 `202`。客户端根据 HTTP 状态和 `collection` 确认发送进度，可轮询流状态或请求离线恢复确认整合。

```json
{
  "ok": true,
  "data": {
    "account_id": "b6d72168-28c6-41af-88ea-fe60629883a8",
    "stream": {
      "stream_id": "42a58ec2-036f-47a3-bf8c-c9e5c457fa11",
      "state": "completed",
      "next_ordinal": 2,
      "integration_state": "pending"
    },
    "page": {
      "ordinal": 1,
      "page_id": "c894d383-326d-4413-bae5-fa2bb1b53889",
      "duplicate": false,
      "collection": {
        "status": "accepted",
        "accepted_records": 2,
        "new_revisions": 2,
        "awaiting_parts": false
      },
      "integration": {
        "status": "pending",
        "confirmed_revisions": 1,
        "pending_revisions": 1,
        "errors": [
          {
            "code": "INTEGRATION_FAILED",
            "message": "Channel data retained for integration.",
            "retryable": true
          }
        ]
      }
    }
  }
}
```

- `page_id` 为已持久化页回执 ID；原字节重试保留该 ID、页计数及序号并返回 `duplicate: true`，整合计数读取当前状态。`accepted_records` 统计本页接受的完整逻辑对象，`new_revisions` 只统计首次提交产生的新修订。有效的渠道专有对象也可收集和确认整合，统一输出数可以为零。
- `page.integration.status` 的值为 `complete`、`pending` 或 `waiting_for_parts`。`confirmed_revisions` 和 `pending_revisions` 只统计本页关联的去重修订。分片尚未完成时 `awaiting_parts` 为真且计数为零。空终页可以返回 `complete`。
- `stream.state` 的值为 `open`、`completed` 或 `abandoned`，描述收集生命周期。`next_ordinal` 为最后接受的序号加一，完成和放弃后保留该数字便于核对回执。`stream.integration_state` 的值为 `complete`、`pending` 或 `waiting_for_parts`，范围是整条流中已接受的页或暂存分片。流处于 `open` 时 `complete` 表示已接收部分的待办清零；窗口覆盖还需要终页。放弃后撤去未完成分片的等待状态，已提交记录继续可整合。
- 服务只使用稳定的错误码、英文安全提示、布尔重试标记和有界状态统计。响应不返回原始健康对象、Apple 身份、授权令牌或归档明文。

## 错误响应

所有未接受的请求返回 `{ "ok": false, "error": { "code": string, "message": string, "retryable": boolean } }`。`retryable` 指原请求在依赖恢复或并发结束后可重试；需要改变内容的错误标为 `false`。校验失败的响应示例。

```json
{
  "ok": false,
  "error": {
    "code": "BODY_MD5_MISMATCH",
    "message": "The request body does not match X-Body-MD5.",
    "retryable": false
  }
}
```

| HTTP | 错误码示例及情况 |
| --- | --- |
| `400` | `BODY_MD5_MISSING`、`BODY_MD5_INVALID`、`BODY_MD5_MISMATCH`、`INVALID_JSON`、`INVALID_REQUEST`。MD5 或 HTTP 格式错误发生在归档前。有效 MD5 的无效上传 JSON 留下受账户约束的原始归档。 |
| `401` | `PAIRING_REQUIRED`，凭证缺失、错误或失效。 |
| `403` | `ACCOUNT_SCOPE`，Owner、调用者或连接范围与当前权限不符。 |
| `404` | `NOT_FOUND`、`STREAM_NOT_FOUND`，未知路由或流。先检查账户范围。 |
| `409` | `BINDING_CONFLICT`、`PAGE_OUT_OF_ORDER`、`PAGE_CONFLICT`、`STREAM_ACTIVE`、`STREAM_CLOSED`、`LEASE_BUSY`，覆盖绑定冲突、越序、重复内容冲突或流状态冲突。租约忙可重试。 |
| `413` / `415` | `BODY_TOO_LARGE` 或 `UNSUPPORTED_CONTENT`，请求体超过上限或内容类型、编码不受支持。 |
| `422` | `INVALID_PAGE`、`INVALID_RECORD`、`INVALID_RECORD_PART`，页、健康对象或分片语义错误，按已归档证据诊断。 |
| `503` | `KEY_UNAVAILABLE`、`STORAGE_UNAVAILABLE` 等，服务无法确认接收。客户端可查询流状态并以相同字节重试。 |

页回执已经提交时，即使随后整合失败，也返回已接受页的 `202` 和待整合状态。签名失败、跨账户、无效页与部分整合失败分别有独立验收。模拟 iOS 客户端按账户查询、配对、等待页回执、重放和检查公开档案的顺序走真实 HTTP 与 ToolChain。
