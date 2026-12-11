# Oura 渠道接入研发审阅报告

2026-12-11 · `feat/oura-sync` · 实现基线 `ec15225`

Oura 的一次同步由前台命令或公共操作触发。Engine 按资源和窗口调度，Link 串行拉取一页，将响应原始字节加密归档，再提交完整渠道修订。Engine 随即逐条调用 Oura 整合器，将统一记录、来源关联和处理回执写入核心库，并确认渠道待办，然后推进下一页。采集成功与整合成功分别记录，因此整合失败时已采数据仍能离线重放。

## 1. 源码结构与入口

| 层与路径 | 运行时职责 |
| --- | --- |
| CLI [`core/applications/cli/main.py`](../core/applications/cli/main.py#L61)、[`sync_output.py`](../core/applications/cli/sync_output.py) | `oura sync` 解析参数、选定目标账户与活跃连接、显示进度。通用 `sync --source oura` 共用账户和窗口处理。 |
| 装配 [`core/bootstrap.py`](../core/bootstrap.py#L25)、[`core/adapters/plugins.py`](../core/adapters/plugins.py#L10) | 创建运行路径、keyring、归档和核心仓库，显式注册 `OuraLink` 与 `OuraIntegrator`，注入 Engine。每个启用渠道模型的 Link 必须恰有一个同源整合器，缺失、重复或接口不匹配在装配时失败。 |
| 公共操作 [`core/toolchain/operations.py`](../core/toolchain/operations.py#L80)、[`core/engine/sync.py`](../core/engine/sync.py#L162) | `ops.sync.run()` 进入 `SyncService.run()`，按所选连接的 `channel_model` 能力路由到 `ChannelSyncService`。独立合成演示仍走 `ObservationMerge`。 |
| Engine [`core/engine/channel_sync.py`](../core/engine/channel_sync.py#L325)、[`channel_integration.py`](../core/engine/channel_integration.py#L162)、[`storage/schema.py`](../core/engine/storage/schema.py#L44) | 编排计划、租约、页间整合和恢复。通用整合逻辑负责读取回执、调用规则、校验来源和输出、覆盖统一记录及确认待办。 |
| Oura Link [`core/adapters/link/oura/`](../core/adapters/link/oura/) | `__init__.py` 提供授权、取令牌和采集入口；`oauth.py`、`store.py` 管授权协议和库；`collection.py` 管资源、切片、游标和重试；`transport.py` 执行有界同步 HTTPS；`channel_models.py`、`channel_store.py` 校验并保存完整渠道记录。加密文件由 [`ArchiveStore`](../core/infrastructure/archive.py#L40) 写入。 |
| Oura 整合 [`core/adapters/integration/oura/`](../core/adapters/integration/oura/) | `__init__.py` 从资源名分发到 `sleep.py`、`activity.py`、`measurements.py`、`assessments.py`、`events.py`、`profile_devices.py`。`builder.py` 共用类型构造、字段状态、血缘、序列分块和预算校验。 |
| 契约 [`core/language/channel.py`](../core/language/channel.py#L8)、[`integration.py`](../core/language/integration.py#L11)、[`health/entities.py`](../core/language/health/entities.py) | `ChannelRevision` 是已提交修订的输入，`IntegrationResult` 是完整输出，`Projection` 承载类型化统一实体数据。Engine 注入限 Owner 和连接的只读 `IntegrationContext`。 |

`health-weave oura sync` 使用已有绑定。省略、留空或不带值的 `--account` 选择已配置默认账户，即使显式传了另一位 `--actor`；`--account self` 指调用者。公共 Python 操作省略 `account_id` 时用 `self`。之后计划、归档、渠道库、核心事务及查询均按目标 Owner 和连接约束。

## 2. 单次同步的运行时序

```mermaid
sequenceDiagram
    participant CLI as CLI / ToolChain
    participant E as Engine
    participant L as Oura Link
    participant O as Oura API
    participant A as 原始归档
    participant C as 渠道 SQLite
    participant I as Oura 整合器
    participant U as 核心 SQLite
    CLI->>E: sync.run 与目标 Owner、连接和窗口
    E->>E: 计划、建任务、取连接租约，先处理旧待办
    loop 资源 → 时间片 → 游标页
        E->>L: 推进 collect 生成器
        L->>C: 分配采集序号
        L->>O: 同步 GET，后续页附 next_token
        O-->>L: HTTP 200 完整响应
        L->>A: 加密落盘原字节与请求上下文
        L->>C: 事务一，提交渠道修订、页回执及待办
        opt 当前页为终页
            L->>C: 验证分页链并登记切片覆盖
        end
        L-->>E: yield 页回执
        loop 每条待整合修订
            E->>C: 读取一条已提交修订
            E->>I: integrate(revision, context)
            I-->>E: 完整统一输出集合
            E->>U: 事务二，覆盖统一记录及关联，写入回执
            E->>C: 单独确认渠道待办
        end
    end
    E-->>CLI: 任务状态及资源级采集、整合结果
```

图中为正常时序。同步开始和每次提交一页后，`drain()` 按待办修订 ID 一次取一条。单条映射或核心写入失败会保留渠道待办，并继续处理后续修订和页面。本次运行用内存游标避免反复尝试同一条失败待办，后续同步或离线恢复会重新处理。连接租约防止同连接的同步、恢复、重整合重叠。运行时写锁保护序号分配、归档和渠道提交、核心提交及确认，也重新检查活动连接和 Owner。HTTP、退避和规则执行均在写锁外。

### 调度与分页

- `_plan()` 在运行开始捕获统一的最新时间，并按注册表顺序生成资源计划。省略 `items` 时选全部 19 项，显式选项会去重并按注册顺序执行。`range` 要求起止，`full` 要求历史起点且结束可省略，`incremental` 要求范围资源各有采集基线，从同窗口类型和时区下的 `collected_through` 回看默认 7 天，并受已有起点约束。范围计算采用 `[start, end)`；CLI 的日期结束值先加一天。默认的最新上界在日期模式为所选时区的次日，在时间模式为本次捕获的时刻。若计划中有日历日期资源，整次计划用日期输入，采样端点再按 IANA 时区换算边界。[计划源码](../core/engine/channel_sync.py#L158)
- `Collector.collect()` 先按资源切窗。日期资源默认最多 21 天，`heartrate` 和 `ring_battery_level` 默认一天，`personal_info` 和 `ring_configuration` 按当前快照各执行一条分页链。每页保持原过滤条件，再附游标。日期端点共用相邻切片的上界，保留平台实际返回的边界记录并按源身份去重。临时文件记当前页链，SQLite 索引查重复游标。空页带新有效游标时继续，空字符串游标或环路报错。终页校验通过后才登记切片。[采集源码](../core/adapters/link/oura/collection.py#L155) · [分页用例](../tests/test_oura_collection.py#L45)
- 单页预算为 16 MiB，DNS 到正文共享 30 秒 deadline，每切片最多 10,000 页。GET 最多 3 次尝试，单资源累计退避最多 30 秒；429 和 5xx 优先采用平台等待提示，401 可触发一次刷新，403 返回资源拒绝。超时或超大页按日期最小一天、时间最小一分钟、深度最多 16 串行细分。Link 按 Owner 与连接取已绑定凭据，刷新前先持久化一次性尝试标记，轮换成功后提交新令牌对；结果不确定时要求重新授权。[传输](../core/adapters/link/oura/transport.py#L131) · [重试](../core/adapters/link/oura/collection.py#L97) · [刷新](../core/adapters/link/oura/__init__.py#L64)

## 3. 三次持久化与统一覆盖

下列位置相对运行根目录，默认根为 `~/.health-weave/record/`。Oura 授权另存在 `data/providers/oura/auth.sqlite3`；下面是同步健康数据的三次持久化。

| 阶段 | 路径与写入内容 | 提交边界 |
| --- | --- | --- |
| 原始页归档 | `data/archive/oura/<connection>/*.enc`。完整成功响应字节、响应哈希及窗口、页序、游标、采集序号等上下文加密落盘。 | 先写文件，再由渠道库读取并校验归档。收到完整 HTTP 200 后才进入这条路径；其中 JSON 或对象校验失败，原始证据仍在。 |
| 渠道提交 | `data/providers/oura/health.sqlite3`。用 19 种私有模型校验已知字段，保存完整对象，保留未知字段和缺失、null、零值的区分。写 `revisions`、`heads`、`pages`、`page_revisions` 等。 | 单页 SQLite 事务。新修订的 `acknowledged=0` 本身就是 outbox。相同源记录、相同内容复用修订；新内容产生修订；较旧采集序号不会回写渠道头。同页同身份不同内容会使该页失败，归档保留。 |
| 核心提交 | `data/core.sqlite3`（schema 2）。`channel_records` 保存整合版本头；`unified_records` 同时承载类型化统一记录及按源记录可索引的关联；`channel_integration_receipts` 保存处理回执。 | 每条渠道修订一个核心事务，原子提交统一输出、关联、版本头和回执。核心库按本地文件权限保护。核心事务成功后另写渠道库确认，两库之间靠回执衔接。 |

### 整合器如何实际工作

1. **调用一条修订。** Engine 通过 `integrators[conn.source]` 选择实现。Oura 整合器在 `_RULES` 按 `revision.resource` 分发，返回 `mapped`、`channel_only` 或 `deleted`。Oura 当前规则根据输入记录生成输出；框架已经提供只读的按渠道记录或统一 ID 查关联的能力，规则使用查询时写入前会复核账户的数据版本。[分发](../core/adapters/integration/oura/__init__.py#L8) · [上下文与事务](../core/engine/channel_integration.py#L76)
2. **以 `sleep` 为例。** `sleep:primary` 是一条 `sleep_episode`，按实际字段还可输出睡眠评估、恢复评估、呼吸和心率等标量、心率与 HRV 序列，以及 30 秒和 5 分钟睡眠分期。分期把连续同类样本合成区间，子键使用字段与样本位置；信号每块最多 256 点。整合前校验单源最多 4,096 个输出、32,768 个解码样本位置等预算。超预算时该修订保持待处理，已提交过的统一结果仍可查询。已知字段有未知编码时原值仍由渠道保留，规则跳过该编码的输出。[睡眠规则](../core/adapters/integration/oura/sleep.py#L13) · [字段及预算](../docs/oura-api/mapping.md)
3. **由框架分配和覆盖统一 ID。** `channel_record_id` 由 Owner、连接、资源和源标识确定，`revision_id` 标识一版已提交内容。`(account_id, channel_record_id, child_key)` 唯一，首次创建生成 `entity_id`，下次同键 **复用 ID 并完整覆盖** payload、时间、字段状态与血缘。消失的子键设为非活动，再出现时复用其 ID。不同源记录即使时间或 origin 一样也各自生成统一记录。明确的 `sleep.type=deleted` 撤回该源的全部子记录，空页可推进已查覆盖但不触发删除。[身份](../core/language/channel.py#L8) · [覆盖逻辑](../core/engine/channel_integration.py#L100) · [库约束](../core/engine/storage/schema.py#L44)
4. **以回执做幂等。** 同 Owner、连接、修订及整合器版本已处理时复用回执并补做确认。较旧修订落后于核心已整合头时记 `superseded` 回执。核心会保留归档 ID、内容哈希、整合器和规则版本。应用从 `health.query` 或 `devices.query` 读统一实体，用 `health.explain` 看血缘，或用 `integration.related` 按任一方向查关联，包含非活动子项时显式指定 `include_inactive=True`。[处理回执](../core/engine/channel_integration.py#L150) · [公共操作](../core/toolchain/operations.py#L57)

## 4. 中断恢复与运行观测

| 中断点或触发条件 | 当前行为 |
| --- | --- |
| 原始页已归档，渠道事务未提交 | `sync.recover` 离线遍历归档，按已认证上下文补登记；无效页报告错误。 |
| 页已提交，切片终态尚未登记 | `reconcile_slices()` 从磁盘页回执重建有起始页、连续游标和终页的链。仅有一部分页时保留已收记录，范围覆盖停在已证实的连续边界。离线恢复不向 Oura 续传游标。 |
| 渠道已提交，整合失败或核心已提交但尚未确认 | 前者重试待办；后者查已有核心回执并补确认。恢复可在平台令牌不可用时运行，原始归档和私有渠道库仍需要原密钥。 |
| 只升级整合规则 | 显式调用 `integration.reintegrate`，按 Owner、连接和资源逐条读当前渠道头，复用同一覆盖事务。已经处理的同修订同版本跳过，因此改变输出的规则需要提高整合器版本。 |

资源结果分别给出采集与整合状态。 `collected_through` 表示终页已验证且连续覆盖的采集边界，`integrated_through` 由相应修订的确认状态计算。即使较旧窗口曾整合完成，较新重叠页出现待办也会限制整合边界，快照没有历史覆盖。CLI 默认在 stderr 报告页码、重试、HTTP 状态、字节、耗时及渠道提交计数，stdout 给资源汇总；`--json` 输出结构化结果。收到条数按平台返回累加，可能包含重叠，与新增修订数、统一实体数含义不同。任务 `partial` 或 `failed` 返回非零退出码。[覆盖计算](../core/adapters/link/oura/channel_store.py#L298) · [恢复与状态](../core/engine/channel_sync.py#L238) · [运行说明](../docs/design/runtime.md)

## 5. 对照本轮决策与验证

| 审阅项 | 当前实现及边界 |
| --- | --- |
| 首个平台是否走通通用框架 | 调度、关联、覆盖和回执在 Engine，平台协议和模型在 Link，业务规则在 Oura 整合器。回归用第二个合成渠道验证独立注册、相同 origin 各自生成记录，以及规则不能跨连接读关联。WHOOP 和 Apple Health 目前参与统一模型设计，尚无连接器。 |
| 串行的实际粒度与吞吐 | 下一页等待本页的渠道提交和待办处理。网络、磁盘与整合耗时串行累加。全局写锁内仍执行页归档、证据读取、解码、渠道事务和终页链登记；恢复重建页链也在 guard 内。源码中的 HTTP 和退避位于锁外，测试对请求也有锁外断言。大页或大归档对其他连接写入的影响尚未量化。 |
| 重复、修订和来源身份 | 常规资源用平台对象 ID；无对象 ID 的心率与电量样本用规范时间戳和设备／来源上下文构造自然键，样本时间被平台更正时会改变自然键。本地采集序号可阻止旧证据晚到覆盖，无法判断一次新请求是否返回上游陈旧值。 |
| 真实平台验收 | 现有证据能确认框架调度、整合及恢复行为。真实授权范围、各资源的边界与分页响应、刷新和系统 keyring 的组合仍需单独联调。本报告的验证使用平台替身和临时存储。 |

**历史对照。** 核对了 12 月 7 日 Oura 绑定会话、12 月 9 日至 11 日「开发 Oura 数据同步功能」会话及其中留存的子智能体交接摘要。12 月 9 日的要求明确指定完整渠道模型先落库与串行分页，历史交接记录也确认了 19 资源的加密修订、待办与重叠窗口恢复。12 月 10 日的会话补充了逐请求进度和分层清理。12 月 11 日的评审将统一整合改成每渠道一个分发入口、单源一对多、按关联覆盖及双向查询；当前实现以 `ec15225` 为准。独立的本地 Codex 持久记忆库无可用条目，历史上下文取自会话和交接摘要。[原同步设计](../docs/superpowers/specs/2026-12-09-oura-sync-design.md) · [整合器评审规约](../docs/superpowers/specs/2026-12-11-channel-integrators-design.md)

**本次复核。** `.venv/bin/python -m unittest discover -s tests` 通过 275 项，`.venv/bin/python -m pip check` 通过。另用仓库中的 Oura Link 实现、HTTP 替身和临时存储走了两页同步及一次更新，确认第二页发出前第一页已进入统一库且待办已确认，更新保留统一 ID，反向查询能定位来源。[端到端同步回归](../tests/test_oura_sync.py) · [串行与归档回归](../tests/test_oura_collection.py) · [CLI 进度回归](../tests/test_sync_progress.py)

## 6. 发现的问题与改进建议

以下三项为审阅基线 `ec15225` 上的发现。后续实现已修复，当前行为见[运行说明](../docs/design/runtime.md)。

1. **恢复任务可能误报中断，也可能漏掉确实中断的任务。** 用合成数据在 `reintegrate` 持有连接租约期间触发 `recover`，渠道恢复正确返回 `SYNC_RUNNING`，但通用恢复仍把这条正在运行的重整合任务标为 `failed / INTERRUPTED`，直到原任务正常结束才恢复为成功。另用两个合成渠道运行 `source='all'`，在建任务后中断，恢复成功后原任务仍是 `running`。该任务的 `connection_id` 为空，现有回收语句按单连接匹配。建议让渠道任务由同一套租约感知的逻辑回收，并为多连接任务记录可以独立恢复的执行状态。验收时覆盖单连接活跃重整合和多连接异常退出。[通用恢复](../core/engine/sync.py#L198) · [任务登记](../core/engine/channel_sync.py#L105) · [渠道恢复](../core/engine/channel_sync.py#L362)
2. **资源结果会把采集失败误写为整合失败。** 用 HTTP 替身复现了第一页已写入统一库且完成确认、第二页返回 403 的情况。任务正确返回 `partial`，资源仅有采集错误，且待整合数为零，但 `integration_status` 仍是 `failed`。这会让 CLI 和 API 使用者误判已落库数据的状态。建议从实际整合结果计算该字段，并用资源覆盖字段表达未采齐的范围。至少区分已采数据已整合、存在整合待办或失败、尚无可整合数据三种情况。[资源状态计算](../core/engine/channel_sync.py#L238)
3. **渠道提交和恢复可减少重复解密与全局锁占用。** 对一份合成归档计数，正常采集时同一文件完整读取并解密两次，分别取响应正文和上下文。没有待整合数据的离线恢复仍执行三次，扫描先解密一次，随后渠道登记再重复两次。登记中的重复读取与模型解码在全局写锁内，已提交页也要走到模型校验之后才命中页回执。建议一次认证读取同时返回正文与上下文，在保持证据校验的前提下，先根据页回执识别已提交页。将可提前完成的模型校验移到锁外，锁内复核连接、Owner 和写入条件。性能验收应同时测每页解密次数、写锁持有时间及两个连接并行操作时的等待时间。[归档读取](../core/infrastructure/archive.py#L60) · [渠道登记](../core/adapters/link/oura/channel_store.py#L116) · [采集写锁边界](../core/adapters/link/oura/collection.py#L186)

**修复复核。** 任务级租约保护活跃任务，离线恢复能辨别并结束中断的多连接任务。后续页采集失败时，已确认的整合仍显示成功。合成验证中，正常采集和离线恢复各对同一归档页解密一次，已登记页跳过重复的模型解码，篡改后的归档仍会报告完整性错误。回归同时验证了正常采集的模型校验位于全局写锁之外。[任务恢复回归](../tests/test_oura_sync.py) · [结果与归档回归](../tests/test_sync_progress.py)

## 7. 开发期测试漏测原因与回归补强

原开发计划要求验证离线恢复、资源级部分结果和短写锁。实际用例分别验证了数据可恢复、单阶段失败和目录扫描有界，未把这些要求进一步拆成可判定的跨阶段场景。对照原计划、`ec15225` 的测试和补强后的结果，可以定位以下缺口。[同步开发计划](../docs/superpowers/plans/2026-12-09-oura-sync.md) · [整合器开发计划](../docs/superpowers/plans/2026-12-11-channel-integrators.md)

| 漏测问题 | 原用例为何通过 | 补强后的验收用例 |
| --- | --- | --- |
| 恢复误报活跃重整合，也漏掉中断的多连接任务 | 活跃任务测试手工插入一条有 `connection_id` 的 `channel_sync`，只验证持有单连接租约的同步。离线重整合测试检查覆盖、回滚和版本回执，执行过程中未触发公共 `recover`。原来的双渠道测试直接调用整合函数验证来源隔离，未经过 `source='all'` 的任务生命周期。 | 保留活跃重整合期间调用公共恢复、立即读取任务状态的回归。多连接用例改为启动真实子进程，在任务登记后、连接租约获取前调用恢复，确认任务仍在运行。子进程随后直接退出，跳过清理代码，父进程再次恢复并核对持久任务状态和 `INTERRUPTED` 错误码。 |
| 后续页采集失败被误报为整合失败 | 原用例分开验证了首个请求就遭拒和采集成功但整合失败。断言主要检查退出码、任务总状态、错误码或表头，`partial` 和两栏表头正确时，资源行某一栏误报也能通过。 | 用实际 CLI 的 JSON 输出断言「第一页已整合，后续页拒绝」的两个阶段状态、错误来源及待办数，并检查统一库。人类输出校验具体资源行和进度状态。另用三页模拟「第一页已确认、第二页整合待办、第三页拒绝」，同时核对进度、两条错误、覆盖边界和可查询记录。 |
| 归档反复解密，模型校验占用全局写锁 | 旧用例检查原始字节、归档扫描是否惰性，以及网络或进度回调是否在锁外。即使同一页被解密多次，或者模型校验在写锁内，返回字节、归档数量与恢复结果仍可完全正确。 | 按归档文件计数，同时覆盖已登记页与已归档但未登记的终页。恢复须离线、每页只认证一次、仅解码待登记的业务数据，并重建完整覆盖。原有回归继续检查模型校验时写锁可获取及篡改证据仍被拒绝。 |

在临时目录复跑 `ec15225`，原有 275 项用例全部通过。保持旧实现并换入当前的关键回归后，7 项中 6 项因预期差异失败，1 项原本正确的三页混合结果仍通过。当前实现全套 281 项通过。归档用例以认证次数、模型解码次数和锁边界为判据，便于在不同机器上重复验证。[任务恢复用例](../tests/test_oura_sync.py) · [结果与归档用例](../tests/test_sync_progress.py) · [测试索引](../tests/README.md)
