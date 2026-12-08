# Oura 开放平台资料

[openapi.json](openapi.json) 是原始 OpenAPI 快照，快照标识为 1.43，`info.version` 为 `2.0`。SHA-256：`235e5f2f762756fc37ea24a894d184a4cdb92743c7d2b909b13ace924bd8a73d`。

实现接入前，核对[官方文档](https://cloud.ouraring.com/v2/docs)的资源、scope、分页、更新/删除和限流要求，记录实际使用的 API 与映射版本。当前已实现 Oura 授权绑定，尚未实现健康数据同步，见[绑定与数据库说明](binding.md)。

原始规范保留原样，直接查阅 JSON 与官方文档，不维护重复导出。JSON 语法检查：

```sh
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
```

语法检查不代表完整 OpenAPI 语义校验或平台联调。

## 2026-12-07 授权实现核对

使用快照 1.43 / API `2.0`，Link 组件版本 `1`、授权库版本 `1`；无健康 mapper，不声明映射覆盖。原始快照未修改。核对 [OAuth 官方文档](https://cloud.ouraring.com/docs/authentication) 和 [v2 文档](https://cloud.ouraring.com/v2/docs)：

- 授权端点为 `https://cloud.ouraring.com/oauth/authorize`，Token 为 `https://api.ouraring.com/oauth/token`，身份为 `/v2/usercollection/personal_info`。官方另提供 universal-link 授权入口，本轮使用快照中的 Web 入口。
- 官方 OAuth 页面新增推荐 S256 PKCE；快照 securitySchemes 没有表达这些参数。本轮同时使用 Secret、随机 state 和 PKCE。
- 回调 scope 已弃用，可能缺失；Token 响应也可能没有 scope。本轮分别保存 requested_scopes 与可空 granted_scopes，未知时不推断已全部授权。
- refresh token 为单次使用；本轮只加密保存，不实现自动刷新或轮换。
- 全部平台请求带 User-Agent。API 401、403、429、网络失败和无效响应分别返回安全错误，不回显响应载荷或凭据。
- 仅使用 personal_info 的稳定 ID 完成控制面绑定，不保存邮箱、身高、体重等资料，不作为健康同步归档。只申请 personal 权限。
- 本地 HTTP 回环回调的真实注册接受性、真实 OAuth、系统 keyring 联调尚待独立用户授权验证。测试仅用平台替身与临时密钥。

## 2026-12-08 新平台授权服务器兼容修正

排查仅使用本地保存的非敏感 Client ID 与回调地址发起未登录授权入口请求，不交换 Token、不访问健康数据。对本次新平台注册应用：旧 `cloud.ouraring.com/oauth/authorize` 无论是否传 `scope=personal` 均返回 `400 invalid_request`；`developer.ouraring.com/authorize` 又重定向到该旧入口；直接访问 `moi.ouraring.com/oauth/v2/ext/oauth-authorize` 返回到 Oura 登录页面的 `302`。回调 URI 已由用户核对一致，因此本次根因是应用与授权服务器不兼容。

当前默认 `modern`：授权端点 `https://moi.ouraring.com/oauth/v2/ext/oauth-authorize`，Token 端点 `https://moi.ouraring.com/oauth/v2/ext/oauth-token`。`legacy` 保留快照中的 cloud/api 端点。两者分别固定到创建的 session，Token 交换不跨端点重试。回调携带 `iss` 时，必须匹配该会话服务器；modern issuer 为 `https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous`。

这些差异未被原始 OpenAPI 1.43 完整表达；原始快照保留不变。平台变更的交叉参考：[Home Assistant 新平台兼容报告](https://github.com/louispires/Oura-Home-Assistant-Integration/issues/71)、[HealthLog 授权服务器说明](https://docs.healthlog.dev/guides/connect-oura/)。本轮确认了登录页可达性，尚未实际登录、授权或交换真实 Token。

授权库仍为 schema 1，增加兼容的 `authorization_server` 列。已有 session 和 binding 默认视为 legacy，避免将已发出的 code 送到新端点；已有应用配置默认以 modern 重试。密文、Account 归属和连接 ID 保持不变。可通过公共操作列出应用的 Client ID、回调和服务器并复用已加密 Secret，不向应用层返回 Secret。

修复版应用与消费 Skill 版本为 `0.1.1`，以便从旧包正常升级。验证：80 项合成/临时目录测试通过（ResourceWarning 按错误处理），覆盖端点配对、issuer、旧库事务迁移、未绑定 Secret 修正、重复回调、空闲连接、取消和关闭中断；editable 安装、pip check、合成演示、wheel 脱离源码执行、指引打包与原始 JSON 语法检查通过。成功页使用合成回调在浏览器检查，确认显示正常、清除查询参数、提供关闭倒计时。无真实登录、Token 交换或健康数据采集。

## 2026-12-08 新版 scope 与回调错误修正

前一次未登录入口探测只验证了登录页可达性，没有验证登录后的 scope 接受性。用户提供的实际回调为 `error=invalid_scope`、描述为 `No valid scope was requested.`；之前程序把所有 OAuth 回调错误都报为用户拒绝，这一错误分类同时修正。

随后直接读取 [Oura 官方 OpenID Connect 发现文档](https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous/.well-known/openid-configuration)，完整原始公开响应保存在 [oauth-discovery.json](oauth-discovery.json)。快照日期 2026-12-08，SHA-256 `3745bbd517f11d9184c83489d610064ea2381c34ac718a08ee51ecf72f3ae530`。其中 scopes_supported 包含 `extapi:personal`，不包含裸 `personal`；Token 端点、issuer、S256 及 client_secret_post 也与当前 modern 配置一致。此响应不包含用户信息、凭据或 Token；原始 OpenAPI 1.43 未改动。

modern 现在明确请求 `extapi:personal`，legacy 保留 `personal`，均只申请绑定所需个人资料权限，不省略 scope 或扩大到全部权限。Token 响应中两种个人资料 scope 拼写均可识别，原始 granted_scopes 保留不变；未返回 scope 时仍为未知。每个会话保存实际请求的 wire scope，历史会话兼容默认值为原来的 `personal`；重新授权更新绑定的 requested_scopes，保留连接与 Owner。

只有 `access_denied` 报 OAUTH_DENIED；`invalid_scope` 报 OAUTH_SCOPE_INVALID，`invalid_request` 报 OAUTH_REQUEST_INVALID，其余按安全白名单处理。错误回调不交换 Token，状态记为 failed；终端和浏览器显示安全错误码及指导，不反射原始 error_description 或任意未知错误文本。
