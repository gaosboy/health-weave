# 项目名词表

本表只约定系统分层、扩展组件和核心实体的名称及必要边界，供设计、开发和讨论统一使用。通用技术词汇、具体字段、状态和处理步骤不逐项收录；这些细节由[架构设计](design/architecture.md)、[健康模型](design/health-model.md)及 Language 契约定义。

新增或改名的分层、组件和核心实体应同步更新本表。代码标识保留约定的大小写；已发布接口的改名遵守架构兼容规约。本表同时标明已实现的渠道契约；其余目标术语不表示相关能力均已实现，具体范围见[运行能力](design/runtime.md)。

## 1. 分层与扩展组件

| 中文名称 | 英文名称 / 代码标识 | 约定 |
| --- | --- | --- |
| 定义层 | Language | 运行时直接使用的 Python 模型、接口和验证代码，统一健康语义；优先使用常规 Python 扩展。 |
| 执行引擎 | Engine | 编排注入的适配器，维护统一数据、同步、事务与恢复；不管理两端插件或运行分析器。 |
| 工具链 | ToolChain | 向 CLI、Skill、脚本及分析器提供统一公共操作，调用 Engine。 |
| 应用层 | Applications | 按 CLI、API、Skill 等入口组织应用，装配分析器与报告组件，经 ToolChain 访问健康数据，将产物写入运行目录 output。 |
| 接入适配器，简称 Link | Adapter-link / `SourceAdapter` | 管理一个数据源的授权、采集、原始归档、渠道模型持久化。 |
| 授权能力 | `AuthorizationAdapter` | Link 的可选授权接口，管理平台私有授权会话、令牌与绑定，Engine 通过注入实例调用。 |
| 渠道整合器 | `ChannelIntegrator` | 每渠道一个组件，通过标准入口将一条渠道修订分发给领域规则，输出零到多条类型化统一记录。 |
| 合成观测合并 | `MergeAdapter` | 独立合成 Observation 演示的选源接口。 |
| 分析器 | Analyzer | 通过公共查询消费统一数据的 Python 组件，由应用侧装配和执行。 |
| 运行上下文 | `bootstrap.Runtime` | 保存组装后的路径、存储与 Engine 依赖，通过 `operations()` 创建公共操作入口，不是独立运行服务。 |
| 基础设施 | Infrastructure | 提供存储、网络、加密等通用技术实现，不定义健康业务语义。 |

## 2. 用户与数据源实体

| 中文名称 | 英文名称 / 代码标识 | 约定 |
| --- | --- | --- |
| 用户账户，简称账户 | `Account` / `account_id` | 系统唯一的用户身份模型，通常对应一个家庭成员，同时关联数据源、拥有健康数据并独立发起调用。 |
| 默认账户 | Default Account | 持久化选定的主用户 Account，受支持的 CLI 操作省略调用者时使用；不另建身份类型，不通过平台登录推断。 |
| 健康资料 | `HealthProfile` | 按账户保存的健康档案，每项属性有独立生效时间和证据。 |
| 数据源，同义词为渠道 | Source / `source` | 注册到系统的外部数据供给渠道。 |
| 平台账号 | Platform account | 外部平台的账号，由对应 Link 私有建模，与系统 `Account` 区分。 |
| 连接 | Connection / `connection_id` | 一个平台账号与一个系统账户的固定绑定；同一账户可有多个连接。 |

Owner 和调用者是 `Account` 在操作中的角色，不另设实体：数据中的 `account_id` 表示 Owner，请求上下文中的 `actor_account_id` 表示发起账户，两者引用同一账户模型。首期保留家庭共享维护，允许两者不同；`self` 始终指当前发起账户。CLI、脚本和智能体是代表账户执行请求的客户端。

## 3. 健康数据与整合实体

| 中文名称 | 英文名称 / 代码标识 | 约定 |
| --- | --- | --- |
| 统一健康模型 | Unified health model | Language 定义的公共健康模型，由各渠道整合器转换已提交渠道记录而来；包含多个实体，与各平台原生结构区分。 |
| 档案字段证据 | `ProfileField` | 已提交修订提供的类型化候选。 |
| 体测历史 | `BodyHeight`、`BodyWeight` | 有独立身份的身高、体重测量。 |
| 睡眠事件 | `Sleep` | 由来源事件或在床窗口定界的一次睡眠。 |
| 睡眠阶段与评估 | `SleepStageInterval`、`SleepAssessment` | 可独立查询和撤回的时间线记录与评估结果。 |
| 体征 | `HeartRateVariability`、`OxygenSaturation`、`RespiratoryRate`、`BodyTemperature`、`BloodPressure` | 有明确方法、单位或配对依据的测量。 |
| 区间活动量 | `StepCount`、`EnergyExpenditure`、`ActivityDistance` | 各自带来源与窗口的累计量。 |
| 活动环 | `ActivityRingSummary` | 来源报告日内各环实际值与目标。 |
| 渠道数据模型 | Channel data model | 每个 Link 定义和持久化的平台结构模型；先完整保存渠道数据，再转换为统一记录。 |
| 渠道记录修订 | `ChannelRevision` | Language 中已实现的不可变已提交版本契约，含 Owner、连接、资源、原生对象键、修订 ID/序号、完整 payload 和归档/哈希引用；支撑离线映射及恢复。 |
| 映射待办 | Mapping outbox | 渠道事务持久保存的待映射修订；核心整合回执提交后确认，崩溃后可重试，不用内存队列保存历史积压。 |
| 资源覆盖 | Resource coverage | 按 Owner/连接/资源/窗口类型/时区保存连续采集和整合边界，分别为 `collected_through` 与 `integrated_through`；不跨缺口，快照无历史覆盖。 |
| 健康记录 | `HealthRecord<T>` | 带账户归属、稳定实体 ID、修订和来源信息的统一健康实体实例。 |
| 来源对象 | Source record / `SourceRecordKey` | 平台在特定连接和资源下的对象，以来源对象键定位，与统一健康实体区分。 |
| 原始归档 | Raw archive | Link 受保护地保存的原始响应、修订及删除证据，供追溯和重放。 |
| 统一投影 | `Projection` | 渠道规则从一条已提交修订生成的类型化实体及稳定语义子键。Engine 按关联覆盖存量记录。 |
| 渠道记录关联 | `channel_record_id` 与 `entity_id` | 可双向查询记录关联，框架按来源与子键维护稳定 ID。 |
| 统一活数据，简称活数据 | Live data | Engine 校验并提交的整合健康事实，是应用健康查询的依据。 |
| 整合策略 | Integration policy / `IntegrationPolicy` | Language 定义的类型化参数，为独立合成流程配置来源优先级，不采用自定义规则语言。 |
| 字段血缘 | Field lineage / `FieldLineage` | 字段结果与来源证据、转换和整合决策之间的可追溯关系。 |
