# Oura 绑定与授权库

本文保留最初账号关联实现的流程。当前支持一次性令牌刷新，且绑定完全省略 scope 参数，由用户在 Oura 页面自主选择可用权限；`--items` 仅用于同步。新会话 `requested_scopes` 为空字符串，`scope_request_mode=user_choice`，实际 `granted_scopes` 单独保留。同步行为见[运行能力](../design/runtime.md)。尚未实现已绑定应用的 Secret 轮换、换绑、解除关联、远端撤销或完整授权删除。平台真实授权需另行用户许可；开发验证只使用替身。

## 命令与账户

```sh
health-weave oura bind
health-weave --actor ACTOR_ID oura bind --account OWNER_ID
health-weave oura bind --port 8766 --timeout 600
health-weave oura bind --callback-path /oura/callback
health-weave oura bind --oauth-server modern
health-weave oura bind --oauth-server legacy
health-weave oura status --account OWNER_ID
health-weave --actor ORIGINAL_ACTOR_ID oura recover --account OWNER_ID
health-weave oura guide
```

`bind` 要求交互 stdin，供用户在自己的终端输入隐藏的 Secret，随后以首尾各四字符、中间星号的方式确认；短于九字符全隐藏，可输入 r 重填，确认后才保存；不要用智能体工具代填或把 Secret 放在参数、管道、聊天里。提示写入 stderr，最终结果或安全错误以 JSON 写入 stdout。没有后台守护进程。`--runtime-dir`、`--output-dir`、`--actor` 为全局选项，放在 `oura` 之前。

首次绑定在空运行目录通过公共操作创建 `Primary user` Account 并持久化默认选择。旧目录已有账户时，让用户明确选择主用户，不猜测第一行或最后登录身份。调用者与 Owner 分别确定，Oura 命令省略 actor 时使用持久化默认值，其他入口仍显式选择调用者；`self` 始终表示调用者。`bootstrap()` 不创建账户。

一个 Account 关联一个 Oura 用户；Oura 用户 ID 与 Account 都有唯一约束。多个 Account 可各自保存不同授权，并共享一个 Oura 应用。应用配置与用户授权分开。用户先通过 `--actor ACTOR_ID accounts create "Name"` 创建其他家庭成员，再为其绑定；重授权更新原连接，不能通过邮箱、显示名称或登录次序改变 Owner。普通 `connect oura` 会在创建任何核心连接前拒绝，提示使用专用交互流程。

## 独立 SQLite 模型

路径为 `<runtime>/data/providers/oura/auth.sqlite3`，私有目录 `0700`，数据库 `0600`，schema `1`。密钥保存于系统 keyring，服务名 `health-weave`，键名由运行目录命名空间和 `oura-auth` 组成。Secret、令牌 JSON、PKCE verifier 使用 Fernet 加密；授权码不保存。没有密钥时禁止替换已有加密数据的密钥。测试注入临时密钥替身，演示文件密钥禁止用于 Oura。

| 表 | 字段与约束 | 用途 |
| --- | --- | --- |
| metadata | version | 私有授权库版本，与核心库独立 |
| applications | client_id 主键；secret 密文；redirect_uri；updated_at；authorization_server | 多用户可共享的注册应用；可修正未被保存授权引用的 Secret；不轮换已绑定应用的共享 Secret |
| bindings | account_id 主键；oura_user_id 唯一；connection_id 唯一；client_id 外键；tokens 密文；requested_scopes；可空 granted_scopes；expires_at；authorized_at；status；authorization_server | 根据 Account 定位唯一平台账号、连接和授权，保留令牌到期时间 |
| sessions | session_id 主键；actor_account_id；account_id；client_id 外键；redirect_uri；state_hash；verifier 密文；tokens 密文；created_at；expires_at；status；connection_id；authorization_server；requested_scopes | 固定调用者与 Owner，隔离会话并恢复中断的绑定 |

SQLite 无法跨文件强制外键，Engine 在接受授权操作前验证核心 Account 的活跃状态；核心 `connections` 维护 Account 外键及 `(source, adapter_account_ref)` 唯一约束。核心库新增 `account_defaults(singleton=1, account_id)`，为向后兼容的增量建表，核心 schema 仍为 `1`；不清库、不自动改绑旧数据。

数据库中的 Account ID、Oura 用户 ID、Client ID、状态与时间为普通元信息，不是加密健康库。授权库不是普通应用查询面：应用只通过公共操作读取安全状态，不能自行读取数据库。`personal_info` 返回的邮箱、身高、体重等字段全部丢弃，仅使用 `id` 作为控制面身份，不保存或整合个人资料。

## OAuth 与短期回调

[官方 OAuth 文档](https://cloud.ouraring.com/docs/authentication)核对日期为 2026-12-07；[本地快照差异](README.md)记录 API 和组件版本。

1. 固定 actor 与 Owner，用户确认后创建 10 分钟有效会话，modern 和 legacy 的授权 URL 均不发送 scope，申请范围记为空字符串表示省略；生成随机 state 和 S256 PKCE。
2. 新绑定默认选择 Cloud（legacy）授权/Token 服务器，包括复用已保存应用；应用确需 modern 时显式选择，既有会话和绑定保持原配对；Token 端点固定到会话，回调含 issuer 时先按精确白名单校验，交换不跨端点重试。Cloud 入口会转入 modern 服务，因此接受 `https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous` 与历史 `https://cloud.ouraring.com`；显式 modern 仅接受前者。接收器与 Link 使用同一白名单，state 与 PKCE 校验不变；绝不从回调 issuer 选择 Token 端点。启动只监听 `127.0.0.1` 的临时 HTTP 接收器。回调 URL 默认 `http://localhost:8765/callback`，不能将登记地址随意改成 IP 或 HTTPS。使用其他端口时同步修改 Oura 应用登记值。默认路径与 OuraApp 一致；已登记旧路径时显式使用 `--callback-path /oura/callback`。复用应用也按本次选项构建 URI，与已保存地址不同时提示核对。授权 URL、临时监听和 Token 交换保持同一地址；既有会话按已保存地址完成，不迁移其 PKCE 或回调值。
3. 打印授权 URL，倒计时 5 秒打开浏览器；失败时用户手动访问。SSH/容器用户应在浏览器所在电脑执行，或自行配置匹配端口的回环转发。转移执行环境会改变运行目录与系统 keyring，不会自动带走原账户和授权。
4. 等待回调期间每两秒显示剩余时间，`--timeout` 限制回调等待，不包含后续同步执行的 Token/身份请求。浏览器回调携带 code。接收器核对 Host、路径、参数基数和 state，错误 state 或无关路径不消费原会话。Link 再次验证 state、issuer、过期时间及 actor/Owner。HTTP 线程只接收和响应，Token 交换与保存均在 `wait()` 调用线程执行，取消后不留下写入授权的后台任务。拒绝授权时不交换令牌。
5. Link 使用 Client Secret 与 verifier 交换令牌，所有平台请求包含 User-Agent，禁止自动跟随平台 HTTP 重定向。Token 字段校验通过后先加密保存，再查询 personal_info 获取稳定 ID。身份核验以 personal_info 实际响应为准，不因 Token scope 缺少 `personal` 或 `extapi:personal` 提前拒绝；原始 scope 字符串保留，健康资源访问也以实际 API 响应为准；若 Token 响应缺少 scope，granted_scopes 保持未知；已弃用的回调 scope 不作为授权证据。prepare 返回 `expected_issuer`（当前 Oura modern issuer）和 `expected_issuers`（该流程的精确白名单），回调接收器使用后者；旧的单 issuer 接收器接口仍保留。
6. 双向唯一检查后，先暂存私有绑定，Engine 提交核心连接，再确认私有绑定。成功页只在整个操作返回后显示。请求日志关闭，响应不包含 code 或 Token，并使用 no-store、no-referrer 与限制性 CSP。
7. 成功页通过带 CSP nonce 的脚本清除地址栏查询参数，倒计时 3 秒尝试关闭；终端确认后服务继续响应 5 秒，倒计时结束后关闭 socket。完全相同的回调可再次显示结果，不重复交换 code；其他 code 返回冲突。拒绝、超时、Ctrl-C 和保存失败也释放监听。关闭期间按 Ctrl-C 仍完成监听清理。没有长期 Web 应用。界面显示成功后再刷新出现连接失败为正常现象。

## 中断与恢复

| 会话阶段 | 中断后的处理 |
| --- | --- |
| waiting | 未使用授权码；取消或到期后重新开始 |
| exchanging | 已开始交换但没有确认令牌落盘，不能安全重用授权码；重新授权 |
| tokens_received | 令牌已加密保存；原 actor 对原 Owner 执行 `oura recover` 重试身份查询和绑定 |
| bound / 私有绑定 pending | 恢复提交核心连接并确认，不重复交换 code |
| completed / 私有绑定 active | 绑定已确认，重复恢复不产生新连接 |
| superseded | 已有更新的授权；清除旧会话令牌，不覆盖新授权 |
| conflict / denied / cancelled / expired / failed | 不改变既有 Owner 归属；按错误提示重新授权或检查目标账户 |

`recover` 返回 `status`、`connections`、`errors`。逐个处理会话，一个失败不阻止后续连接确认；有成功也有失败时返回 `partial`，CLI 非零退出。过期、缺少必要权限或无效身份等终止性会话退出恢复队列；临时网络失败保留可恢复状态。更新的授权不会被旧会话覆盖，共享连接的多个中断会话只确认一次。

当远端已经颁发令牌但本地保存失败，无法保证自动恢复，需重新授权。OAuth 副作用不属于 SQLite 事务。健康同步现已支持一次性 Token 刷新；绑定恢复中的过期或不确定授权按安全错误提示重新授权。普通 `recover` 是健康归档恢复，与 `oura recover` 区分。健康 `purge` 不删除该授权库，也不撤销 Oura 访问权限；完整删除能力未实现。

## 注册指引维护

共享资源位于根目录 `resources/`：[中文版](../../resources/oura-registration-zh.html)与[英文版](../../resources/oura-registration.html)通过链接切换，共用 `oura-registration.css` 和 `imgs/img-1.png` 至 `img-4.png`。四张截图依次展示应用列表、注册表单、凭据位置和授权页；第四张使用示例应用 Data4Oura 展示 Allow all。第三步由用户自主选择所需权限，Allow all 仅为可选项。程序不发送 scope 限制，个人资料权限仍用于确认用户身份；旧的受限授权需重新绑定。

资源以 `core.resources` 随 wheel 分发。`oura guide` 默认打开英文，`oura guide --language zh` 打开中文；两者都会将两种页面、样式和一份共用图片导出到 `output/guides/`，安装版也可离线浏览。图片可点击查看原图。替换截图时应遮挡凭据和私人信息，不要提交真实 Secret、令牌或私人授权资料。

## 应用复用与新平台兼容

应用列表经 `ops.authorization.applications('oura')` 返回 Client ID、回调地址和服务器，不返回 Secret。向导选择已有应用后，Link 在私有库中解密复用 Secret。输错尚未被绑定或保存令牌引用的 Secret 时，可选择配置新应用并重新输入相同 Client ID；旧的等待会话会取消。已有 binding 或 tokens_received/bound 会话引用的共享 Secret 不允许被覆盖。

modern 授权入口为 `https://moi.ouraring.com/oauth/v2/ext/oauth-authorize`，Token 为 `https://moi.ouraring.com/oauth/v2/ext/oauth-token`；legacy 保留 cloud/api 端点。2026-12-08 使用用户本地 Client ID 的未登录入口比较确认旧入口返回 400，新入口跳转登录页 302；未实际登录或交换真实 Token。见[差异与来源记录](README.md)。

兼容迁移在检查 schema 版本之后以 SQLite 显式事务添加 authorization_server 列；旧 session/binding 固定为 legacy，旧应用配置在历史迁移中默认 modern，账户、连接和密文保留。自 2026-12-10 起，新会话不再沿用该默认值，而是默认 Cloud；既有会话和绑定不改动。未知 schema 版本不执行迁移。交互借鉴 OuraApp 的分步、颜色、凭据复用和退出倒计时；保留 Health Weave 的独立 Account Owner、身份核验和失败恢复机制。

0.1.2 按 [官方发现快照](oauth-discovery.json) 修正 modern scope 名称。只有 access_denied 算用户拒绝；invalid_scope 返回 OAUTH_SCOPE_INVALID，不交换 Token。用户先前失败的授权需重新开始，不能用 OAuth recover 修复尚未颁发的令牌。这是当时的受限范围策略；2026-12-09 已由用户选择权限、不发送 scope 的实现替代，见下节。

## 0.1.3 凭据确认与诊断

Secret 确认提示属于显示掩码，存储仍为 Fernet 加密。首尾各显示四字符，中间固定八个星号；八字符以内不显示任何明文。用户输入先去掉首尾空白，内部空白或不可打印控制字符拒绝。复用应用时也可输入 r 重新填写；已绑定或有已保存 grant 的共享 Secret 仍受轮换限制。被重新输入替代的值不写入应用配置。

HTTP Token 401 与身份查询 401 分别标为 OAUTH_TOKEN_UNAUTHORIZED 和 OAUTH_IDENTITY_UNAUTHORIZED；平台安全 error 字段 invalid_client / invalid_grant 在 Token 阶段分别标为 OAUTH_TOKEN_CLIENT_INVALID / OAUTH_TOKEN_GRANT_INVALID。消息和网页只使用白名单及固定提示，原始响应描述、URL、授权码和令牌均不回显。

公共操作 `application_secret_matches` 进行内存比对，只返回布尔值；不会返回本地 Secret。显式授权的 `diagnose_application` 用已保存应用凭据，分别发出一次表单认证、一次 HTTP Basic 认证请求，均使用独立的合成无效 code；只返回方法、HTTP 状态及安全错误码，永不保存返回 Token 或查询健康内容。HTTP Basic 按 OAuth 规则先 form-encode Client ID/Secret，再 Base64 编码至 Authorization header，且不重复放入请求体。正常绑定未改变认证方式，也不重试一次性 code。

## 2026-12-09 用户自主选择权限

确认旧默认绑定固定 `extapi:personal` / `personal` 导致健康范围未申请。当前授权 URL 完全不带 scope（不是 scope 空值，也不是枚举全部权限），保留 state、S256 PKCE、issuer 和服务器配对校验。删除 bind 的 `--items`/公开 prepare 的 items 参数，sync 的 `--items` 不变。旧会话的 requested_scopes 原样保存，重新绑定成功后同一连接记录新的省略申请模式。Token 返回哪些权限就记录哪些；缺失维持未知，已知未授予的资源仍拒绝同步并提示重新绑定。公开依据为 [Oura OAuth 文档](https://cloud.ouraring.com/docs/authentication)；modern 的实际授权页面仍需独立平台验证，不以合成测试声称完成。
