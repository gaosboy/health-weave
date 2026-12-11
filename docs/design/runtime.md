# 运行能力与公共操作

应用版本 `health-weave 0.1.6`，组件契约 `1`。本文记录当前源码能力；目标设计见[架构](architecture.md)与[健康模型](health-model.md)。Oura Link 组件版本 `4`、渠道 schema `oura-1.43`、Oura 整合器版本 `1`。核心 SQLite schema `2` 以来源头和关联索引支持单源映射。

## 两条可运行链路

Oura 已实现授权、完整渠道采集、统一映射、整合、查询和离线恢复。所有验证使用合成平台、临时目录和密钥替身；这不等于真实授权、真实分页或操作系统 keyring 已完成联调。WHOOP 和 Apple Health 仅作为模型设计参考，连接器未实现。

```mermaid
flowchart TD
    CLI[CLI / Python API] --> TC[ToolChain]
    TC --> E[Engine]
    E --> L[Oura Link: 串行请求一页]
    L --> A[加密原始字节归档]
    A --> S[Oura 渠道模型 / 不可变修订 / 待映射记录]
    S --> MAP[Oura 整合器 / 按资源分发规则]
    MAP --> U[覆盖统一记录 / 关联 / 整合回执]
    U --> ACK[确认渠道待映射记录]
    TC --> Q[统一健康或设备查询]
```

合成 `DemoLink` 仍提供旧的范围采集 → ObservationMerge → 固定快照分析 → HTML 报告链路，用于安装与存储烟雾验证。其静息心率为 60、70、80 bpm，均值 70 bpm。此独立演示不约束 Oura 新模型；新 Oura 心率不会自动被当作静息心率。

入口在 `core/toolchain/operations.py`；Engine 在 `engine/service.py`、`sync.py`、`channel_sync.py`。Link 管理授权、HTTP、原始归档及渠道模型。Oura 整合器按资源分发已提交修订，Engine 统一管理双向关联和原子覆盖。应用不直接访问任一健康数据库。

## Oura 绑定和命令行同步

在用户控制的本地交互终端使用系统 keyring；不要传入 `--demo-keys`：

```sh
health-weave oura bind
health-weave oura status
health-weave oura sync --mode range --start 2026-11-01 --end 2026-11-30 --items daily_activity,sleep,heartrate
health-weave oura sync --mode full --start 2020-01-01 --items daily_activity,sleep,heartrate
health-weave oura sync --mode incremental --items daily_activity,sleep,heartrate --overlap-days 7
```

`oura bind` 在 modern 和 legacy 下都完全省略授权 URL 的 `scope` 参数，由用户在 Oura 页面选择应用可用权限；绑定入口不再接受 `--items`，该参数仅用于选择同步项目。新绑定默认 Cloud（`legacy`），包括复用已保存应用；modern 需显式选择。既有会话及绑定继续使用各自固定端点。验证绑定用户仍需个人资料访问，以实际 personal_info 响应为准，不根据 Token scope 字符串提前拒绝。健康资源同样以实际 API 响应校验权限，403 安全报错；原始 scope 仅作元信息保留。绑定成功不代表具备全部健康权限；旧授权不会自动扩大，需要调整时显式重新绑定。Oura 返回的实际权限按原始拼写保留，未返回时仍为未知。新版压力、设备等项目在旧授权服务器可能不可用；资源 403、令牌拒绝与空结果分别报告；403 本身不能区分用户权限、订阅或平台限制。授权向导仍使用 state、S256 PKCE、issuer 校验、临时回环回调，以及按会话固定的 modern/legacy Token 端点。Cloud 入口可跳转新版服务，故接收器和 Link 对其可选 issuer 接受精确的 Oura modern 值与历史 Cloud 值；显式 modern 只接受 modern 值。不按域名后缀宽松匹配，不从 issuer 改选 Token 端点。回调默认 `http://localhost:8765/callback`，与 OuraApp 一致；旧路径需显式使用 `--callback-path /oura/callback`。URL、监听和 Token 交换使用同一会话地址，旧会话不会改写。详情见[授权说明](../oura-api/binding.md)。

`oura sync` 默认输出人类可读进度（stderr）及最终资源表格（stdout），`--json` 关闭进度并保留原结构化结果。每个实际数据 HTTP 尝试显示下载中、逻辑窗口、页码/尝试号、HTTP 状态、响应大小及耗时；渠道事务完成后才报告收到条数与新增版本数。重试、失败、自动拆分和资源完成状态单独提示；最终采集与整合分栏，partial/failed 不显示为成功。收到条数保留 API 重叠语义，不冒充去重实体数。仅 TTY 且未设置 `NO_COLOR`、`TERM` 不为 dumb 时使用前景/背景色；重定向保持纯文本。Ctrl-C 返回 130，已提交数据保留。通用 sync 和 API 的 JSON 默认行为不变；日期边界和映射语义未改变。

后续页采集失败时，已提交并确认的数据仍报告整合 `succeeded`。如果采集失败且本次没有可整合的数据，整合状态为 `not_run`。有待整合修订时为 `pending`，独立的整合错误也可报告 `failed`。已采齐范围以 `collected_through` 为准。

公共 Python `ops.sync.run(progress=callback, ...)` 可订阅不可变 `SyncProgress` 元信息。Engine 仅向声明 `progress_events` 的渠道适配器传递可选 progress 关键字，旧 collect 签名仍可用。事件包含计数/窗口/安全错误码，不包含载荷、上游 ID、游标、HTTP URL、Token 或原始异常文本；不持久化事件。回调在写锁之外串行执行；普通观察者异常会禁用该观察者，不改变采集、确认、重试及恢复结果。

首次绑定向导可以初始化主账户；同步命令只使用已有账户，不自动创建账户。已配置默认 Account 时，`oura sync` 与通用 `sync/query/recover` 可以使用该调用者；`--actor ACTOR_ID` 显式覆盖调用者。Oura 同步的 `--account OWNER_ID` 选择该 Account 关联的 Oura，省略、空字符串或不带值时选择已配置默认 Account，即使显式指定了其他 `--actor` 也不改变默认目标；没有默认账户或目标没有活跃 Oura 关联时明确报错。显式 `--account self` 始终是调用者，不因选择家人而切换身份。`sync --source oura` 使用同样的账户选择规则，公共 Python 操作省略 `account_id` 时仍为 `self`。每个 Account 仍至多绑定一个 Oura 用户，重新授权保留原连接且不能换绑到其他 Owner。

通用命令支持同样的模式：

```sh
health-weave --actor ACTOR_ID sync --account OWNER_ID --source oura --mode range --start 2026-11-01 --end 2026-11-30 --items daily_activity,sleep
health-weave --actor ACTOR_ID query --account OWNER_ID --entity sleep_episode --start 2026-11-01 --end 2026-12-01 --limit 100
health-weave --actor ACTOR_ID recover --account OWNER_ID
```

CLI 同步的日期结束值包含当日；公共 Python 同步与查询日期区间均为 `[start,end)`。时间戳结束值排除该时刻。`--timezone` 默认 UTC，用于日期窗口转换为采样边界；不从偏移量推断 IANA 时区。包含日汇总的项目组合要求日期输入；仅时间采样可使用带时区时间戳。报告日期独立保留，不伪造 UTC 零点事件。

模式含义：

- `range`：必须提供开始、结束与可选项目列表。
- `full`：必须提供明确的历史开始；结束省略时截至本次运行捕获的最新时刻/日期。
- `incremental`：每个范围资源必须已有成功采集基线；从各自采集进度回看默认 7 天至最新，不取全局最大时间。更早修订需要范围回补。

省略 `--items` 选择全部 19 个注册资源。未知或空项目列表在请求前拒绝。`personal_info` 与 `ring_configuration` 是当前快照，每次执行只抓一次（仍处理平台分页），不声称历史覆盖。当天数据仍可能变化，已检查窗口不等于设备已完整上传。

## 完整渠道模型和统一实体

平台 snapshot `1.43` / API `2.0` 的 19 个资源均有独立类型化渠道定义。保留所有返回字段、原值/单位、嵌套 contributor/series、缺失/null、未知新增字段和枚举。字段是否映射到统一模型不会影响渠道完整保存。非健康字段如 email、ring ID、固件配置也保留在私有渠道模型，普通健康查询不返回渠道原始 JSON。

统一实体位于 `language/health/entities.py`：Observation、HealthProfile、睡眠与阶段、训练、自然日活动、生理周期、恢复/睡眠/压力评估、冥想、标签、休息模式、睡眠建议、序列、关系和设备类型。WHOOP/Apple 结构已用于验证周期、分类区间、关联、源设备与测量方法设计；未提供对应同步入口。

SDNN、RMSSD 与方法未确认的 Oura HRV 不互相填补；绝对皮温与体温偏差分开；Oura readiness 与 WHOOP recovery 等评分保留平台语义。缺失、null、0、pending、unscorable、invalid 等状态分开。完整[资源与字段映射清单](../oura-api/mapping.md)说明已映射、渠道保留及非健康字段。未知编码和超出受支持映射工作预算的数据仍保留渠道原文并报告映射失败，不静默截断。

一条渠道记录可产生多条统一记录。每条统一记录只关联一条渠道记录。更新时框架按稳定渠道记录 ID 和子键覆盖内容并复用统一 ID，同时撤回不再输出的子记录。不同来源记录各自保留自己的统一输出。

## 公共 Python 操作

```python
from core.bootstrap import bootstrap
runtime = bootstrap()  # 只组装依赖；不会授权或创建账户
ops = runtime.operations('ACTOR_ACCOUNT_ID')
result = ops.sync.run(account_id='OWNER_ACCOUNT_ID', source='oura',
                      mode='range', start='2026-11-01', end='2026-12-01',
                      items=('daily_activity', 'sleep'))
page = ops.health.query(account_id='OWNER_ACCOUNT_ID', entity='sleep_episode', limit=100)
for record in page.records:
    print(record.entity_id, record.start, record.end, record.reporting_date)
# page.coverage['next_cursor'] 可传入下一页；范围、Owner、实体类型及数据修订必须匹配。
explanation = ops.health.explain(page.records[0].entity_id, account_id='OWNER_ACCOUNT_ID') if page.records else None
devices = ops.devices.query(account_id='OWNER_ACCOUNT_ID')
```

`health.query` 返回类型化统一记录，包含 UTC 事件时间、报告日期、字段状态和血缘；`devices.query` 独立返回设备实体，`health.query(entity='all')` 不混入设备电量。查询分页最多 1000 条且聚合载荷预算 4 MiB，超出时提供下一页，单条超出预算则明确失败；数据修订改变后拒绝旧游标。选择生理标量用 `entity='observation'`；新标量使用 `metric`、`method`、`aggregation`、`context` 明确测量语义。

`integration.related` 按 `channel_record_id` 或 `entity_id` 查询关联，支持 `limit`、`cursor`、`include_inactive`。结果包含来源记录、当前修订、整合器和规则版本及子记录 ID。应用通过现有统一查询读取记录内容。

`integration.reintegrate` 按账户、连接及资源离线处理当前渠道版本。升级整合器版本后调用该操作可覆盖已有结果。同一个修订和版本的回执使重跑可继续。独立的合成 Observation 流程仍使用 `integration.rebuild`。两项新增操作同时可通过 JSON 分发使用。`sources()` 返回渠道整合器版本。同步任务以 `status` 和分阶段结果表示是否成功，CLI 对部分成功或失败返回非零退出码。

## 串行分页、预算与进度

资源按注册顺序串行；每个资源依次处理时间片、游标页，不并行、不预取。日期请求默认最多 21 天，密集时间采样默认 1 天；这不是宣称平台存在通用的 21 天限制。日期接口含端点边界的说明不足，因此请求共用的上界并完整保留平台返回对象，以幂等去重处理边界重复，只登记逻辑半开窗口覆盖。不虚构平台不支持的 `limit` 参数。

每页最多 16 MiB；DNS/连接/TLS/响应头/正文共享 30 秒 deadline。DNS 解析使用不携带凭据的短生命周期子进程，超时杀死并等待退出，HTTPS 保持同步；不留下 HTTP 后台请求。HTTP 不跟随带凭据重定向。GET 至多尝试 3 次，单资源等待预算 30 秒，优先服从 Retry-After/reset。超时或页面过大时串行细分窗口（日期最小一天、时间最小一分钟、最大深度 16）；不能进一步切分则明确失败。

每个窗口游标最多 10000 页；游标历史和页清单留在磁盘。归档扫描不排序汇总全部文件；映射从渠道逐条读取。序列按有界样本块映射。受支持的映射工作上限见映射清单；超过预算保留渠道数据和待处理记录。采集与映射失败记录按类型汇总，不随失败记录数量无限增长。

- `collected_through`：完整分页链已持久化到渠道模型的连续边界，包括成功空窗口。
- `integrated_through`：对应最新已采集义务均已映射并提交的连续边界；新的待映射重叠窗口会阻止旧覆盖掩盖滞后。

两者可不同。查询 `coverage.channels` 返回实际资源、窗口种类、时区与两种进度，`pending_batches` 返回待整合修订数量。支持的统一投影整合完成不表示每个渠道字段都有统一等价字段；渠道专有保留范围单独披露。

## 存储、事务与恢复

运行根目录默认 `~/.health-weave/record/`；源码和分发包不含运行状态。Oura `providers/oura/auth.sqlite3` 加密保存授权，`providers/oura/health.sqlite3` 加密保存渠道载荷、源标识与回执上下文；最小账户/资源/时间索引及计数为明文。原始页位于 `archive/oura/<connection>/*.enc`。核心统一库与报告不加密，依赖本地权限/磁盘保护。合成演示文件密钥只允许内置 demo 来源。

归档先落盘，再以渠道事务提交不可变修订、页回执和待映射记录。Engine 调用渠道整合器，以核心事务提交来源关联、统一实体、血缘和幂等回执，然后确认渠道待处理记录。不声称两个 SQLite 数据库共享原子事务。

`recover` 无需有效平台令牌即可补登记孤立归档、重建已完成分页链覆盖、重做待映射记录并确认已提交回执。归档认证时一次读取原始字节和上下文，已登记且有页序的页复用回执。核心已提交而渠道未确认时直接确认，复用核心回执。已有更新投影可安全淘汰旧失败修订。旧采集顺序不能覆盖新渠道/整合头；这不意味着能识别平台在后次请求返回的陈旧内容。普通空响应不推断删除。

采集、恢复和重整合使用非阻塞连接级租约。同步及重整合另外持有任务级租约，让恢复识别包括多连接和连接切换间隙在内的活跃任务。文件写锁保护归档发布、连接状态复核和持久化提交，HTTP、退避、渠道模型校验以及离线分页链重建的读取阶段在锁外。清理连接先阻止继续采集或应用待映射数据，再删除统一贡献、渠道数据、待处理队列、覆盖、归档与登记产物；保留其他 Owner。健康清理不等于撤销平台授权或保证 SQLite/备份的全部物理擦除。当前不支持整体账户删除、范围删除、秘密轮换或远端撤销。

授权自动刷新保留服务器配对，并在一次性 refresh_token 交换前持久化尝试标记，成功后原子保存新令牌对。交换结果不确定或新令牌尚未保存就崩溃时要求重新授权，不重用可能已消费的 refresh_token。

## 验证边界与后续范围

开发验证使用 `.venv/bin/python -m unittest discover -s tests`、`pip check`、安装后 CLI 及忽略目录中的合成 demo。还需用户单独授权后进行真实 Oura 权限、分页、刷新与 keyring 联调；测试不能替代这些平台验证。

当前没有 WHOOP/Apple 连接器、webhook、定时任务、模糊事件匹配、手工合并、自动整合器升级迁移、全平台临床/路线/ECG模型或所有新实体的分析报告。本轮仅完成脚本与公共操作，消费 SKILL 文件与打包产物不更新，留待下一轮。

授权状态中的 `requested_scopes` 对新会话记录为空字符串，表示未发送 scope 参数；`scope_request_mode=user_choice` 区分该模式与旧的显式范围。`granted_scopes` 独立记录实际授予值，缺失不推断为全部授权。公开 Cloud OAuth 文档说明未限定 scope 时可提供全部可用权限，但 modern 页面实际展示及客户端允许范围仍需另行用户授权联调；如平台拒绝未限定请求，保持安全错误，不回退为硬编码 scope。

本地测试清理工具 `tests/reset_runtime.py` 提供 `--oura-data`（Oura 渠道库、原始归档及同步任务）与 `--unified-data`（全部账户/来源的统一数据、关联、回执及任务），保留账户及授权。Oura 数据有统一引用时须组合两者；清理授权有渠道依赖时再组合 `--oura-auth`。单独清理统一层会先重置 Oura acknowledged，再清核心库，保留原始数据供离线 recover；报告需另选 `--outputs`。工具默认只预览，显式 `--apply` 执行，拒绝活动写锁/同步租约及不安全数据库路径，跨文件操作不声称整体原子性。参数详见[测试维护说明](../../tests/README.md)。

旧版核心库的健康数据清理须同时选择 `--unified-data --oura-data`。脚本移除旧健康表并初始化 schema 2，保留账户、连接和授权。
