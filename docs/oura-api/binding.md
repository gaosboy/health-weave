# Oura 绑定与授权库

本轮实现账号关联，不实现 Oura 健康同步、令牌刷新、Secret 轮换、换绑、解除关联、远端撤销或完整授权删除。平台真实授权需另行用户许可；开发验证只使用替身。

## 命令与账户

```sh
health-weave oura bind
health-weave --actor ACTOR_ID oura bind --account OWNER_ID
health-weave oura bind --port 8766 --timeout 600
health-weave oura status --account OWNER_ID
health-weave --actor ORIGINAL_ACTOR_ID oura recover --account OWNER_ID
health-weave oura guide
```

`bind` 要求交互 stdin，供用户在自己的终端输入隐藏的 Secret；不要用智能体工具代填或把 Secret 放在参数、管道、聊天里。提示写入 stderr，最终结果或安全错误以 JSON 写入 stdout。没有后台守护进程。`--runtime-dir`、`--output-dir`、`--actor` 为全局选项，放在 `oura` 之前。

首次绑定在空运行目录通过公共操作创建 `Primary user` Account 并持久化默认选择。旧目录已有账户时，让用户明确选择主用户，不猜测第一行或最后登录身份。调用者与 Owner 分别确定，Oura 命令省略 actor 时使用持久化默认值，其他入口仍显式选择调用者；`self` 始终表示调用者。`bootstrap()` 不创建账户。

一个 Account 关联一个 Oura 用户；Oura 用户 ID 与 Account 都有唯一约束。多个 Account 可各自保存不同授权，并共享一个 Oura 应用。应用配置与用户授权分开。用户先通过 `--actor ACTOR_ID accounts create "Name"` 创建其他家庭成员，再为其绑定；重授权更新原连接，不能通过邮箱、显示名称或登录次序改变 Owner。普通 `connect oura` 会在创建任何核心连接前拒绝，提示使用专用交互流程。

## 独立 SQLite 模型

路径为 `<runtime>/data/providers/oura/auth.sqlite3`，私有目录 `0700`，数据库 `0600`，schema `1`。密钥保存于系统 keyring，服务名 `health-weave`，键名由运行目录命名空间和 `oura-auth` 组成。Secret、令牌 JSON、PKCE verifier 使用 Fernet 加密；授权码不保存。没有密钥时禁止替换已有加密数据的密钥。测试注入临时密钥替身，演示文件密钥禁止用于 Oura。

| 表 | 字段与约束 | 用途 |
| --- | --- | --- |
| metadata | version | 私有授权库版本，与核心库独立 |
| applications | client_id 主键；secret 密文；redirect_uri；updated_at | 多用户可共享的注册应用；现阶段不覆盖已有不同 Secret |
| bindings | account_id 主键；oura_user_id 唯一；connection_id 唯一；client_id 外键；tokens 密文；requested_scopes；可空 granted_scopes；expires_at；authorized_at；status | 根据 Account 定位唯一平台账号、连接和授权，保留令牌到期时间 |
| sessions | session_id 主键；actor_account_id；account_id；client_id 外键；redirect_uri；state_hash；verifier 密文；tokens 密文；created_at；expires_at；status；connection_id | 固定调用者与 Owner，隔离会话并恢复中断的绑定 |

SQLite 无法跨文件强制外键，Engine 在接受授权操作前验证核心 Account 的活跃状态；核心 `connections` 维护 Account 外键及 `(source, adapter_account_ref)` 唯一约束。核心库新增 `account_defaults(singleton=1, account_id)`，为向后兼容的增量建表，核心 schema 仍为 `1`；不清库、不自动改绑旧数据。

数据库中的 Account ID、Oura 用户 ID、Client ID、状态与时间为普通元信息，不是加密健康库。授权库不是普通应用查询面：应用只通过公共操作读取安全状态，不能自行读取数据库。`personal_info` 返回的邮箱、身高、体重等字段全部丢弃，仅使用 `id` 作为控制面身份，不保存或整合个人资料。

## OAuth 与短期回调

[官方 OAuth 文档](https://cloud.ouraring.com/docs/authentication)核对日期为 2026-12-07；[本地快照差异](README.md)记录 API 和组件版本。

1. 固定 actor 与 Owner，用户确认后创建 10 分钟有效会话，请求 `personal` 权限；生成随机 state 和 S256 PKCE。
2. 启动只监听 `127.0.0.1` 的临时 HTTP 接收器。回调 URL 默认 `http://localhost:8765/oura/callback`，不能将登记地址随意改成 IP 或 HTTPS。使用其他端口时同步修改 Oura 应用登记值。
3. 打印授权 URL，倒计时 5 秒打开浏览器；失败时用户手动访问。SSH/容器用户应在浏览器所在电脑执行，或自行配置匹配端口的回环转发。转移执行环境会改变运行目录与系统 keyring，不会自动带走原账户和授权。
4. 浏览器回调携带 code。接收器核对 Host、路径、参数基数和 state，错误 state 或无关路径不消费原会话。Link 再次验证 state、过期时间及 actor/Owner。拒绝授权时不交换令牌。
5. Link 使用 Client Secret 与 verifier 交换令牌，所有平台请求包含 User-Agent，禁止自动跟随平台 HTTP 重定向。Token 字段校验通过后先加密保存，再查询 personal_info 获取稳定 ID。若 Token 响应缺少 scope，granted_scopes 保持未知；已弃用的回调 scope 不作为授权证据。
6. 双向唯一检查后，先暂存私有绑定，Engine 提交核心连接，再确认私有绑定。成功页只在整个操作返回后显示。请求日志关闭，响应不包含 code 或 Token，并使用 no-store、no-referrer 与限制性 CSP。
7. 服务在上下文结束时关闭 socket；成功、拒绝、超时、Ctrl-C 和保存失败均释放监听。没有长期 Web 应用。界面显示成功后再刷新出现连接失败为正常现象。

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

当远端已经颁发令牌但本地保存失败，无法保证自动恢复，需重新授权。OAuth 副作用不属于 SQLite 事务。当前不刷新令牌；access token 过期后恢复需要重新授权。普通 `recover` 是健康归档恢复，与 `oura recover` 区分。健康 `purge` 不删除该授权库，也不撤销 Oura 访问权限；完整删除能力未实现。

## 注册指引维护

单文件资源位于 [oura-registration.html](../../core/applications/resources/oura-registration.html)，随 wheel 分发，`oura guide` 将其导出到 `output/guides/` 并尝试打开。四个 `figure[data-screenshot]` 分别预留应用列表、注册表单、凭据位置和授权页面截图。可嵌入脱敏后的 data URI 图片，保持单文件离线可用。不要提交真实 Secret、令牌、私人授权页面或用户资料。
