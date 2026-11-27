# 多数据源健康系统重构方案

> **状态：历史实施计划，已过时。** 2026-11-26 的架构简化已调整 Language、两端扩展、应用分层及运行目录。下文的 Engine 插件管理、分析器调度和旧目录安排不再适用；本文仅供回顾，不能直接照单执行，开发前须根据当前架构另编实施计划。

**Goal:** 将当前 Oura 专用应用重构为统一健康模型、独立平台授权与原始归档、可配置跨源整合的系统，并实际接通 Oura 和 WHOOP。

**Architecture:** Language 定义统一健康模型与公共协议；Adapter-link 接入、归档并映射平台数据；Adapter-merge 执行匹配与整合；Engine 编排适配器并提交统一活数据；ToolChain 为分析器插件和上层应用暴露统一操作。数据源和应用消费侧通过安装式插件独立扩展。首期为本地模块化单体。

**Tech Stack:** Python、Pydantic v2、标准库 SQLite、已有 cryptography/keyring 能力、unittest；采用安装式 Python 插件发现，不要求运行期热更新，不引入消息中间件或微服务。依赖在首个实施任务中锁定并验证。

**Spec:** [架构设计](../../design/04-multi-source/multi-source-architecture.md)、[统一模型](../../design/04-multi-source/unified-health-model.md)。

**适用说明：** 用户账户采用[项目名词表](../../glossary.md)约定的 `Account`，Owner 和调用者是账户的角色，首期保留家庭共享维护。本计划的其他任务拆分仍须在执行前按当前架构重新校准，不能以旧存储拆分或旧插件编排约定覆盖架构设计。

## Global Constraints

- 健康领域模型、字段含义和扩展定义唯一归属 `health_app/language/`。
- 上层只能通过 `toolchain/operations/`；Engine 通过契约编排 Link 和 Merge，bootstrap 配置通用插件发现，不因新插件修改核心代码。
- 数据源 Link/Merge 与应用侧分析器均有原子组件、安装式插件、版本化契约和独立启停；新架构发布后的核心升级必须符合架构文档第 3.5 节的兼容规约。
- 平台账号/授权模型由各自适配器定义，独立数据库保存，不进入公共健康模型。
- 原生支持多个家庭成员用户账户；每个账户独立关联数据源、拥有健康数据并作为调用者发起请求，不另建与账户分离的系统用户或 Owner 账户。
- 请求绑定 `RequestContext.actor_account_id`，目标及健康数据 Owner 使用 `account_id`，两者都引用 `Account`。首期家庭共享允许两者不同；`self` 指当前发起账户，查询与整合仍按目标 Owner 限定。
- 原始健康响应先归档落盘，活数据后整合；归档失败不得写入该页活数据或推进检查点。
- 所有来源记录保留在归档中，整合规则可配置，结果带字段级来源与版本；归档不进入普通日志或业务查询。
- 未接来源的特有字段允许为空，空值原因可识别；不同评分与不同测量语义不得强并。
- 本次 Oura 专用 v1 到新架构的切换允许不兼容；新架构发布后的核心迭代须兼容受支持的插件和数据。不允许删除用户现有数据或凭据。
- 在新 `health_app/` 与新数据目录中实施；现有 `oura_app/` 和 v1 Skill 在切换前可独立运行。
- 脱敏/合成数据用于测试；真实 OAuth 和同步仅在用户授权后联调，不能把离线测试当作平台联调成功。
- 现有 3 秒开浏览器、60 秒授权、页面 3 秒尝试关闭、成功后服务 5 秒关闭及 NO_COLOR 行为列为 Oura 新入口验收项。

## 1. 交付阶段与切换条件

| 阶段 | 交付 | 能独立验证的结果 |
| --- | --- | --- |
| A：契约与归档底座 | 唯一 Language、两端插件契约、加密归档与恢复 | 双平台合成数据通过同一模型；Link/Merge/Analyzer 独立加载并通过契约检查 |
| B：统一活数据引擎 | 账户/连接、同步管线、整合与血缘 | 双来源离线归档可产生可解释的统一活数据，并在策略变更后重算 |
| C：真实平台接入 | Oura、WHOOP 各自授权、同步与映射 | 两个平台执行同一契约测试，账号库隔离，公开能力差异如实报告 |
| D：应用切换 | 统一 ToolChain、报告、Skill 与新发布 | 应用不解析平台 payload，来源参数可选择渠道，新包与旧数据隔离 |

建议先冻结 Language 和来源契约，并从阶段 A 就用 Oura/WHOOP 双方 fixture 验证；不能先把现有 Oura 模型简单搬到 Language，再为 WHOOP 补洞。

## 2. 共享接口约定

以下是任务之间的公共边界，不是本轮新增实现。具体类均在对应任务中定义，禁止后续任务自行发明同名不同义的接口。

```text
Language:
  HealthRecord[T], FieldState, FieldLineage, SourceRecordKey, EvidenceRef
  SourceDescriptor, SourceCapabilities, ConnectionRef, AccountRef, Account, RequestContext
  DateRange, InstantRange, HealthQuery, QueryResult
  SyncRequest, SourceSyncPlan, ArchivedBatch, CandidateBatch, SourceChange
  SyncResult, IntegrationResult, FieldExplanation, ArchivePayload
  MergeDescriptor, MergeInput, MergeResult
  PluginManifest, AnalyzerDescriptor, AnalyzerRequest, AnalysisResult
  IntegrationPolicy, IntegrationDecision, RebuildRequest, RebuildDiff
  AuthorizationRequest, AuthorizationSession, AuthorizationStatus

Engine:
  Engine.start(config) -> Engine
  AccountService.create(display_name) -> Account
  AccountService.list() -> list[Account]
  AccountService.get(account_id) -> Account
  AccountService.update(account_id, changes) -> Account
  AccountService.validate_context(context: RequestContext) -> Account
  AccountService.resolve_owner(context: RequestContext, account_id=None) -> Account
  AccountService.deactivate(account_id) -> Account
  AccountService.delete(account_id, deletion_plan) -> DeletionResult
  ConnectionService.bind(account_id, source, adapter_account_ref) -> ConnectionRef
  IngestionService.run(request: SyncRequest) -> SyncResult
  IntegrationService.apply(batch: ArchivedBatch) -> IntegrationResult
  IntegrationService.rebuild(request: RebuildRequest) -> RebuildDiff
  QueryService.query(request: HealthQuery) -> QueryResult
  QueryService.explain(account_id, entity_id, field) -> FieldExplanation

Adapter:
  SourceAdapter.describe() -> SourceDescriptor
  authorization.begin(request: AuthorizationRequest) -> AuthorizationSession
  authorization.complete(session_id, callback) -> AuthorizationStatus
  authorization.disconnect(adapter_account_ref, revoke_remote) -> None
  sync.plan(request: SyncRequest) -> SourceSyncPlan
  sync.fetch_and_archive(plan: SourceSyncPlan) -> iterator[ArchivedBatch]
  archive.read(batch: ArchivedBatch) -> ArchivePayload
  mapping.normalize(batch: ArchivedBatch) -> CandidateBatch
  changes.decode(verified_event) -> SourceChange

Adapter-merge:
  MergeAdapter.describe() -> MergeDescriptor
  MergeAdapter.merge(input: MergeInput) -> MergeResult

Analyzer:
  Analyzer.describe() -> AnalyzerDescriptor
  Analyzer.run(request: AnalyzerRequest, context: AnalyzerContext) -> AnalysisResult

ToolChain:
  HealthOperations(engine, context: RequestContext) -> accounts/sources/connections/sync/health/integration/archives/analyses/plugins 子接口
```

`SyncResult` 包含作业、连接任务和资源窗口状态；`IntegrationResult` 包含变更实体、冲突和修订；`FieldExplanation` 包含选中证据、规则、原因和可用性。`ArchivePayload` 仅内部可见，不作为健康查询结果。`MergeInput` 包含同账户实体组的统一候选快照、现有分组与修订、策略及模型版本；`MergeResult` 包含统一模型结果、匹配关系、字段血缘、冲突和预期基准修订。

## 3. 任务拆解

每个任务先写具体行为测试并确认失败，再实现，再运行对应测试。下述每项验收案例应落成测试，而非只检查文件或字段名称是否出现。每个任务完成后提交限定范围的改动；不在一个提交中夹带密钥、归档或用户数据。

### Task 1：建立 Language 单一契约源

**Files**：新建 `health_app/language/health/{base,time,units,sleep,workout,activity,observation,assessment,annotation,device}.py`、`language/extensions/registry.py`、`language/contracts/{authorization,sync,query,integration,plugins,analysis}.py`、`language/ports/{source,merge,analyzer}.py`、`pyproject.toml`；测试 `tests/language/test_health_models.py`、`test_extensions.py`、`test_dependency_rules.py`。新增测试目录包含 `__init__.py`，保证 unittest discover 递归发现。

**输入/输出**：输入统一模型文档；输出共享接口约定中的所有 Language 类型，尚不包含网络或数据库行为。

- [ ] 写测试：秒与毫秒不被隐式混用；naive datetime 被拒绝；比例超范围失败；零与 missing 区分；恢复力评分不接受 readiness 字段别名。
- [ ] 写测试：未声明扩展被拒绝；已声明的可空 WHOOP 字段在 Oura-only 记录中有效；单独导入 Language 不加载平台、存储或系统密钥库。
- [ ] 定义严格类型、单位和纯验证器；定义通用实体、契约和 Protocol；从模型导出 JSON Schema，不维护第二份手写 schema。
- [ ] 固定支持的 Python/依赖范围，增加 `scripts/export_health_schema.py`，输出至 `docs/health-schema/`，形成可比较的模型版本；同时版本化 Link、Merge、Analyzer 和公共操作契约。
- [ ] 运行 `python3 -m unittest discover -s tests/language` 与 `python3 scripts/export_health_schema.py`。

**验收**：Oura 与 WHOOP 的合成睡眠可表示为同一个 SleepEpisode；既能保留平台特有字段，又不会把二者的评分强并。

### Task 2：实现受保护的渠道原始归档

**Files**：新建 `health_app/infrastructure/{crypto,atomic_files,keyring}.py`、`adapters/common/archive_store.py`、`adapters/link/oura/archive/store.py`、`adapters/link/whoop/archive/store.py`；测试 `tests/adapters/test_archive_store.py`。

**输入/输出**：消费 Language 的 EvidenceRef/ArchivedBatch；提供 `append(envelope) -> ArchivedBatch`、`read(batch) -> ArchivePayload`、`pending() -> iterator[ArchivedBatch]`。渠道对象格式由渠道模块决定，通用组件只处理密文分段和原子写入。

- [ ] 写测试：响应中含未知字段、显式 null 和重复 JSON 键时保留原始响应字节；归档能解密重读并校验哈希。
- [ ] 写测试：磁盘写入失败、段文件被截断、索引更新前崩溃后可恢复；不完整尾段不能被消费。
- [ ] 写测试：归档正文、请求白名单以外的认证头、日志中不能出现合成 Token；普通日志不包含健康字段值。
- [ ] 实现分段加密归档、清单/索引、完整性验证和恢复扫描；提供占用统计与显式保存期限配置。
- [ ] 运行 `python3 -m unittest discover -s tests/adapters -p 'test_archive_store.py'`。

**验收**：未正常解析的平台响应仍可追溯；归档失败可见且阻止后续消费。

### Task 3：建立多用户账户、统一活数据库与来源索引

**Files**：新建 `engine/storage/{health_repository,runtime_repository,migrations}.py`、`engine/accounts/{service,repository}.py`、`engine/connections/service.py`、`resources/migrations/health/001.sql`、`resources/migrations/runtime/001.sql`；测试 `tests/engine/test_accounts.py`、`test_identity.py`、`test_health_repository.py`、`test_transactions.py`。

**输入/输出**：消费 Account/RequestContext/ConnectionRef/HealthRecord/FieldLineage；输出统一账户生命周期、发起身份及目标 Owner 解析、账户绑定、实体读写、来源关联、修订与幂等回执的事务接口。

- [ ] 写测试：一个账户可绑定两个渠道；相同邮箱不自动合并账户；相同平台远端 ID 在不同连接中不碰撞。
- [ ] 写测试：创建多个家庭账户后，每个账户都能独立作为发起账户关联渠道和查询自己的数据；显示名称可重复；缺少发起账户上下文时明确报错，不能从目标 ID 反推身份。
- [ ] 写测试：爸爸账户指定妈妈为目标时，调用身份仍是爸爸、结果 Owner 仍是妈妈；随后查询 `self` 返回爸爸数据，不同 Owner 的记录不参与同一匹配或整合。
- [ ] 写测试：活数据、血缘和 ingestion receipt 任意一步失败必须全部回滚；授权记录、连接和写入数据的账户不一致时拒绝同步。
- [ ] 实现统一用户账户的创建、列表、详情、更新、停用与请求上下文校验；入口显式选择当前账户，`self` 或省略目标解析为当前发起账户，显式目标不切换身份。
- [ ] 验证请求、后台任务及其恢复固定保存发起账户与目标 Owner；停用账户不能继续发起请求，系统自动触发使用连接 Owner 上下文并记录触发类型。
- [ ] 实现健康库和运行库独立迁移；平台 Token 不进入这些表；记录分组 ID 不随优先来源切换而改变。
- [ ] 建立 `source_record_links` 的归档索引，只保存来源键、有效状态、归档引用，不复制平台健康 payload。
- [ ] 运行 `python3 -m unittest discover -s tests/engine -p 'test_identity.py'`、`test_health_repository.py` 与 `test_transactions.py` 对应测试。

**验收**：家庭多个账户各自可调用、可拥有连接和数据，共用同一健康 schema；家人协助操作时发起身份与目标 Owner 可追踪，数据不混合，不另建一套调用者账户。

### Task 4：实现独立的跨源合并适配器与重算服务

**Files**：新建 `adapters/merge/{sleep,workout,observation}/`、`engine/integration/{replay,service}.py`；测试 `tests/adapters/merge/`、`tests/engine/test_integration.py`、`test_matching.py`、`test_replay.py`；合成 fixture 放 `tests/fixtures/{oura,whoop}/`。

**输入/输出**：消费 CandidateBatch/IntegrationPolicy；实现 MergeAdapter 的 `describe()`、`merge()`，以及 Engine 的 `apply()`、`rebuild()` 与策略 dry-run。Engine 编排 Link 重建候选并调用 Merge；候选不成为另一套对外活数据。

- [ ] 写测试：两来源同一次训练只生成一个统一事件，能量不能相加；同日两次不同训练不被误合并。
- [ ] 写测试：睡眠阶段与总时长作为一致性组选择；HRV 测量方法不明时不与 RMSSD 直接替换；绝对皮温不能填入温度偏差。
- [ ] 写测试：来源优先级变化、主来源删除、用户拆分/合并、显式 null、稀疏 patch、迟到旧版本都产生正确且可解释的结果。
- [ ] 在各 Merge 适配器中实现保守事件匹配、确定性选源与字段组；返回合并决策，由 Engine 事务保存 mapper/merge/策略版本、字段血缘与活数据修订。
- [ ] 实现 dry-run 差异与重放：同样归档和版本组合应生成相同业务结果；差异比较忽略运行时间和任务 ID。
- [ ] 写合并适配器契约测试：固定候选快照和版本时结果一致；不访问平台凭据或活数据库；升级后旧版本仍可重放。
- [ ] 运行 `python3 -m unittest discover -s tests/engine -p 'test_integration.py'`、`test_matching.py` 与 `test_replay.py` 对应测试。

**验收**：已有两平台合成归档即能验证整合，无需等待真实 WHOOP 账号联调；每个选中的字段可追溯。

### Task 5：实现 Engine 生命周期、注册表与适配器编排

**Files**：新建 `engine/lifecycle/{container,registry,leases}.py`、`engine/ingestion/{planner,runner,recovery}.py`、`bootstrap.py`；测试 `tests/engine/test_sync_pipeline.py`、`test_runtime.py`、`tests/contracts/test_source_contract.py`。

**输入/输出**：消费 SourceAdapter Protocol、SyncRequest、ArchivedBatch；实现 Engine、IngestionService 与 SyncResult；编排 Link 和 Merge，并管理生命周期、并发与事务。

- [ ] 写测试：安装并启用第三个 FakeSource 或替换 FakeMerge 后重启即可发现，不修改 Engine 或 bootstrap；未知渠道、合并适配器不兼容及渠道/连接不一致明确报错。
- [ ] 实现入口声明、插件清单、版本与依赖检查、显式启停和冲突报告；单插件加载失败不妨碍其他插件，停用/卸载不删除用户数据。
- [ ] 写测试：分页重复 token、部分资源 403、429 重试预算、归档失败、中途取消、窗口提交后确认前崩溃和进程间重复任务。
- [ ] 写测试：同一实体组并发提交发生版本冲突时重新读取并合并；合并适配器失败不会产生部分可见活数据；适配器升级不会被旧回执误判为已处理。
- [ ] 实现按连接/资源/窗口的任务状态、归档先行、健康事务回执、检查点协调及启动恢复；禁止全部 `list(source)` 后再一次性入库。
- [ ] 定义全体适配器共用契约测试；从平台支持与当前授权两个维度报告能力，不把不支持项目当同步失败或数值 0。
- [ ] 运行 `python3 -m unittest discover -s tests/engine` 与 `python3 -m unittest discover -s tests/contracts`。

**验收**：FakeSource 可以完成历史、范围、增量任务和故障恢复；部分失败不会推进失败窗口。

### Task 6：按新协议重新接入 Oura

**Files**：新建 `adapters/link/oura/{manifest,adapter}.py`、`auth/{models,store,service}.py`、`api/{client,pagination}.py`、`mapping/{sleep,activity,assessment,signals,annotations}.py`、`events/decoder.py`；测试 `tests/adapters/oura/`。

**输入/输出**：实现 SourceAdapter；消费现有 Oura 规范，向公共管线输出归档引用和 Language 候选。

- [ ] 写授权/Token 轮换与并发刷新测试；验证平台账号与 Token 只写 Oura 私有库。
- [ ] 验证 Oura 私有授权记录及连接索引都记录同一 `account_id`；绑定任务中断后可恢复或明确标记待修复。
- [ ] 为现行 20 种资源建立能力与映射清单：正常映射、只归档未业务映射、非健康元数据三种状态必须明确。
- [ ] 写映射测试：睡眠时长、阶段与嵌套序列、日汇总、采样缺失/修订、temperature_deviation、运动类型和能量、标签与删除类型；未知字段保留归档并计数。
- [ ] 移植已验证的 Oura 请求、授权校验和回调接收逻辑；去除其中对旧 Core 与旧 records 表的依赖。
- [ ] 实现平台支持的修改/删除解释、速率限制和刷新；请求头和日志严格脱敏。
- [ ] 运行 `python3 -m unittest discover -s tests/adapters/oura` 和通用契约测试。

**验收**：Oura-only 系统已能使用统一模型读取数据；保留平台独有指标和原始归档，不依赖旧 payload_json 查询。

### Task 7：接入 WHOOP v2 并验证第二渠道

**Files**：新建 `docs/sources/whoop/` 官方规范快照与映射说明；实现 `adapters/link/whoop/` 对应模块；测试 `tests/adapters/whoop/`。

**输入/输出**：实现与 Oura 相同的 SourceAdapter；平台账号、授权、归档与原始 DTO 完全独立。

- [ ] 核对并固定公开 v2 资源契约，覆盖 profile、body measurement、cycle、sleep、recovery、workout；不得调用未公开接口填补缺口。
- [ ] 写授权测试：需要刷新时请求 offline，轮换 Token 原子保存，并发刷新串行化，撤销后停止任务。
- [ ] 验证 WHOOP 私有授权记录和连接索引都关联目标账户；不同家庭成员的平台账号不能静默相互绑定。
- [ ] 写映射测试：毫秒转秒、kJ 转 kcal、生理周期与自然日区分、待评分状态、UUID sleep/workout 与 cycle 标识区别。
- [ ] 写 webhook 测试：recovery 事件中的 sleep UUID 不能直接作为 cycle ID；去重、乱序更新、删除与回查重试正确。
- [ ] 声明不支持的公共实体/连续采样能力，返回结构化 unsupported，不生成假空记录。
- [ ] 运行 `python3 -m unittest discover -s tests/adapters/whoop`、通用契约测试和双平台整合测试。

**验收**：接入第二渠道不修改 Engine 分支、报告字段解释或公共查询模型；真实联调另记授权环境与覆盖范围。

### Task 8：提供统一 ToolChain 和登录交互

**Files**：新建 `toolchain/operations/{application,connections,sync,health,integration,archives,analyses,plugins}.py`、`toolchain/plugins/`、`toolchain/cli/{main,console,authorization}.py`、`__main__.py`；测试 `tests/toolchain/test_operations.py`、`test_cli.py`、`test_authorization_flow.py`、`test_analyzer_plugins.py`。

**输入/输出**：消费 Engine 和 Language 契约；输出公开 HealthOperations 和 `python3 -m health_app`。

- [ ] 写测试：CLI、脚本和测试 FakeWeb 入口得到同一结构化结果；没有入口直接导入具体适配器或直接查询 SQLite。
- [ ] 实现统一的 source、connection、account 参数校验、能力查询、授权状态、范围/全量/增量同步、健康查询和字段解释。
- [ ] 暴露统一用户账户管理、当前账户上下文建立及显式删除入口；家庭共享允许当前账户操作其他成员，Engine 校验发起账户与目标状态，但不要求两者相等。
- [ ] 实现分析器插件的安装发现、版本校验、启停、执行和结构化结果；查询上下文提供账户与输入修订，并对跨修订结果标记过期或重算。
- [ ] 写测试：安装独立分析器后可分析已有统一数据而无需修改渠道和核心；插件异常不影响其他分析器；结果记录插件版本、输入修订和数据覆盖情况。
- [ ] 授权交互仅做浏览器打开和呈现，保持现有已验证倒计时/超时/颜色行为；后台或无 TTY 场景返回可交互说明，不阻塞读取隐藏输入。
- [ ] 为档案查看、重整合 dry-run、断开连接和数据删除提供各自显式操作；不能用 disconnect 代替 purge。
- [ ] 运行 `python3 -m unittest discover -s tests/toolchain`。

**验收**：`source=oura` 和 `source=whoop` 走同一个操作；source=all 能聚合状态并保留单连接错误。

### Task 9：重写统一报告与派生结果失效

**Files**：新建 `engine/queries/service.py`、`engine/analytics/{datasets,dependencies}.py`、`applications/activity_trend/`、`resources/report_templates/`；测试 `tests/engine/test_queries.py`、`test_derived_invalidation.py`、`tests/toolchain/test_reports.py`。

**输入/输出**：消费 HealthQuery/QueryResult；生成只依赖公共字段的报告数据集和 HTML，不读取归档。

- [ ] 写测试：同一归一化输入无论来自哪一平台，公共报告行为一致；缺少步数时显示未知/覆盖不足，不显示 0。
- [ ] 写测试：同一训练跨源去重；跨午夜/跨时区与 cycle 边界正确；所有查询固定账户。
- [ ] 写测试：新同步、来源删除、策略切换和人工修正导致缓存失效；模板变更与数据变更均参与缓存键。
- [ ] 将趋势报告作为内置 Analyzer 插件，验证它和外部安装的分析器使用同一公开查询接口和插件契约。
- [ ] 保留来源解释和覆盖率，不把来源特有评分包装成新的通用健康结论。
- [ ] 运行上述 query、invalidation 与 reports 测试。

**验收**：删除旧报告中的 Oura 字段解析后，报告仍可由统一活数据生成。

### Task 10：补齐删除、归档政策和恢复演练

**Files**：新建 `engine/connections/purge.py`、`engine/ingestion/audit.py`；测试 `tests/engine/test_purge.py`、`test_crash_recovery.py`、`test_retention.py`；更新隐私说明与运行手册。

**输入/输出**：消费账户/连接作用域和清理计划；输出 dry-run 清单与可恢复执行状态，不将敏感值放进审计日志。

- [ ] 写测试：断开连接保留活数据；显式删除来源后重新整合剩余来源；删除账户移除所有归档、活数据、修订、报告和专用密钥。
- [ ] 写测试：删除一个账户仅清理其 Owner 范围，不按 `actor_account_id` 级联删除它协助维护的家人数据；其他 Owner 的历史发起引用可指向最小账户 tombstone，未完成工作按架构规则停止。
- [ ] 写测试：归档到期后保留的活数据明确标识不能重放，不返回伪造的原始证据。
- [ ] 注入进程终止点：归档前后、健康事务前后、检查点确认前后、凭据轮换与连接绑定之间；重启可确定性恢复。
- [ ] 归档达到空间配额时可见地停止采集；密钥缺失时禁止用新密钥覆盖旧密文。
- [ ] 运行上述 purge、recovery、retention 测试。

**验收**：有一致的用户数据生命周期，归档不是永久无法删除的隐私副本。

### Task 11：独立发布 v2 Skill 并切换

**Files**：修改 `scripts/build_skill.py`、`skill_package/{build.json,SKILL.md}`、`skill_package/scripts/{run,setup}.py`、`README.md`、`AGENTS.md`；测试 `tests/test_skill_build.py` 与新的端到端测试。

**输入/输出**：消费完整 `health_app`；新 major 版本与渠道中立的配置/数据目录。建议 v2 使用 `HEALTH_ENV`、`HEALTH_DATA_DIR` 和各平台独立配置命名空间，默认 `~/.local/share/health-data/`，不读取旧 Oura 数据目录。

- [ ] 打包只包含运行代码、Language、各适配器资源、模板和入口脚本；检查不含归档、数据库、私有配置、密钥或真实夹具。
- [ ] 验证发布包能发现启用的内置及外部 Link、Merge 和 Analyzer 插件；不兼容插件给出可操作错误。
- [ ] 建立新架构核心契约基线和回归夹具：兼容升级保留受支持旧插件行为与旧数据可读性；破坏性变更提供旧契约适配或迁移，兼容验证不通过时阻止升级。
- [ ] 全新目录安装并初始化，在无凭据环境查看渠道能力；授权两个平台后绑定同一账户并进行小范围同步验收。
- [ ] 将 Skill 指令改为统一 source/connection/account 入口，明确归档用途和业务查询边界。
- [ ] 保留 v1 ZIP 与旧库只读备份，更新架构文档和实际运行指令后切换；不创建旧 API 的长期兼容门面。
- [ ] 运行完整 `python3 -m unittest discover -s tests`、新打包测试、解压启动与干净环境检查。

**验收**：v2 可独立安装运行，现有 v1 数据和平台授权不被隐式破坏；发布说明明确破坏性变更。

## 4. 现有模块的处置

| 当前模块 | 处置 |
| --- | --- |
| `core/record/model.py`、`records/samples` JSON 表 | 重写为 Language 实体与 Engine 活数据存储；不原样搬迁 |
| `core/record/sync.py` | 拆成通用 ingestion、Adapter-link 的 fetch/archive/mapper、Adapter-merge 与 Engine 编排；资源目录离开 Engine |
| `core/account/*` | 平台账号、Token 和 OAuth 放适配器；统一用户账户、发起身份、Owner 绑定及操作状态放 Engine |
| `link/oura_v2/api.py` | 请求与协议经验可复用，改由 Oura Adapter 封装，不暴露平台字典给上层 |
| `action/operations/__init__.py` | 改为统一 ToolChain Operations；将装配与业务服务分离 |
| `action/operations/report.py` | 拆查询数据集、失效管理与渲染；删除平台字段直接解析 |
| `common/storage.py` 的 DataObject | 通用 SQLite 能力可保留思路；不再用无类型表包装类代替领域模型 |
| 配置、加密、回调、截止期限工具 | 逐项审计后复用；补齐渠道隔离、进程间刷新和日志保护 |
| 已有测试 | 保留为行为参考；新契约建立后替换旧结构断言，不要求结构兼容 |

旧数据若需要导入，只能做独立、显式、可重复执行的归档导入工具；旧 `payload_json` 可作为合成归档输入，再走同一映射/整合管线。没有用户要求时不把迁移旧数据加入首期交付，也不自动清库。

## 5. 总体验收清单

- [ ] 两个平台以同一个公共实体与操作契约接入；报告没有来源格式分支。
- [ ] 新增数据源或分析器大多数情况下只需安装并启用相应插件；两端原子组件可独立测试、升级和停用。
- [ ] 新架构发布后，核心模型、工具和引擎升级按版本规约验证既有插件和数据兼容性；v1 到新架构的首次切换按约定允许不兼容。
- [ ] 账号授权独立定义和保存；正常日志、查询、Skill ZIP 中没有凭据或原始健康载荷。
- [ ] 原始数据完整归档，未知字段、错误响应和删除证据不被静默丢弃。
- [ ] 活数据字段有语义、单位、缺失原因与可追溯来源，平台特有字段可空。
- [ ] 同事件不重复计数，评分不混算，生理周期不冒充自然日。
- [ ] 重放与重整合可解释、可恢复、可做差异预览；数据/策略变更使报告失效。
- [ ] 部分失败、延迟评分、权限不足、撤销、刷新竞争、限流及断电恢复都有针对性测试。
- [ ] 清理操作覆盖归档与衍生副本，且不会误删其他账户/来源数据。
- [ ] 家庭每位成员都有可独立调用的用户账户并关联自己的平台账号；跨账户请求同时记录发起账户及目标 Owner，`self` 不随目标变化，结果和整合始终按 Owner 限定。
- [ ] 真实 Oura 与 WHOOP 联调覆盖情况另行记录，不与离线测试结果混为一谈。

本轮只编写方案，未执行上述开发与测试命令。当前应用代码与发布包的行为未因本文发生变化。
