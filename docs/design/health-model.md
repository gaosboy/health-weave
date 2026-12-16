# 统一健康数据模型与整合规则

状态为渠道与统一模型的设计约束。分层与持久化边界见[架构](architecture.md)，已实现类型及限制见[运行能力](runtime.md)。

本文用词统一遵照[项目名词表](../glossary.md)；实体及字段的可执行定义仍由 Language 提供，流程与存储边界以[架构设计](architecture.md)为准。

统一记录使用模型版本 `3`。以下类型和查询可由合成渠道使用。[Apple Health 接收服务](../apple-health-api/README.md)已接入原生映射。Oura 的新模型映射另行接入。

## 1. 渠道模型与统一模型

“统一”指业务字段、语义、验证和查询契约统一，不要求睡眠、运动、采样、评估都塞进一条大记录，也不要求把含义不同的两个评分改成一个数字。

Language 通过运行时导入的 Python 模型、接口和验证函数定义健康实体与基础类型；各渠道整合器将单条渠道记录转换为这些类型，Engine 保存统一记录和来源关联。上层通过统一查询消费公共实体。平台原始数据保留在渠道模型与归档。

系统持久化两类业务模型：每个 Link 私有的完整渠道模型，以及 Language 定义、供应用读取的统一模型。渠道模型保存原始字段名、数值、单位、嵌套结构、对象关系、未知枚举和私有扩展，不以当前 mapper 能力裁剪字段。原始加密归档另作为准确字节及获取上下文的证据，不能替代渠道模型；授权 schema 仍是 Link 私有控制状态。

强制顺序为归档 → 渠道事务（修订、页回执及 outbox）→ 渠道整合器读取已提交修订 → 统一记录、关联及回执事务 → outbox 确认。采集成功与统一整合成功分别持久化。新模型不以旧两指标 Observation、旧渠道接口或旧健康库兼容为约束；保留 Accounts、调用者选择、授权绑定和凭据，旧健康状态不能被自动删除。

## 多账户归属

`Account` 是系统使用者的统一账户，通常对应现实中的一位家庭成员；同一账户既独立关联渠道，又是统一健康数据的 Owner，也以自身身份发起消费数据的请求。系统原生支持多个用户账户，不另建与账户分离的调用者或 Owner 账户。其不可变 `account_id` 同时用于账户身份引用与健康数据归属，但不是身份认证凭据或平台用户 ID。账户定义及管理边界见[架构设计的用户账户章节](architecture.md#5-账户与连接)。`HealthProfile` 是关联账户的健康资料，不是另一种身份。

统一数据和渠道数据都以 `Account` 确定归属。每条健康记录必须关联且只关联一个数据所有者。`HealthRecord<T>`、`ChannelRevision` 和归档信封显式携带 `account_id`。序列成员、阶段、字段血缘、分页回执等从属证据可通过强制关联的父记录或固定 Owner 的连接获得相同账户。平台原始载荷按收到的内容保留，由系统信封负责记录归属。

写入、查询、整合、离线重放和清理均校验账户与连接归属。记录身份与关联在所属账户内解析，来源 ID 相同、时间重叠或数值相等的不同账户数据各自保持独立。新写入要求有效的目标 Account，账户或父引用缺失、归属不一致时拒绝写入。渠道授权记录、连接索引、同步任务和报告也关联其所属账户。

请求上下文 `RequestContext.actor_account_id` 表示发起账户，操作参数和健康数据中的 `account_id` 表示目标 Owner，两者都引用同一账户模型。首期家庭共享维护允许两者不同；省略目标或使用 `self` 时指发起账户，显式操作家人数据不切换发起身份。任务固定保存两者，客户端和后台执行器不成为新的用户身份。查询范围、事件匹配、整合、重放、缓存和删除仍按 Owner 限定，不能跨 Owner 混合数据。

`HealthRecord<T>`、连接、归档和分析结果中的 `account_id` 始终是 Owner，不因协助操作而改为调用者。发起账户记录在操作上下文及任务中；删除账户按 Owner 清理数据，不删除它曾协助操作的其他账户数据。独立调用和数据归属使用同一账户，安全追踪所需的两种角色引用不构成第二套账户。

## 2. 实体集合

| 实体 | 粒度与用途 | 主要字段示例 |
| --- | --- | --- |
| `HealthProfile` | 每户一份独立档案 | 逐字段生效、撤回和解释 |
| `BodyHeight`、`BodyWeight` | `body_height`、`body_weight` 测量历史 | `height_m`、`weight_kg`，有限正数 |
| `HeartRateVariability` | `heart_rate_variability` | `value_ms` 和 `method`（sdnn、rmssd） |
| `OxygenSaturation`、`RespiratoryRate`、`BodyTemperature` | `oxygen_saturation`、`respiratory_rate`、`body_temperature` | `ratio`、`breaths_per_minute`、`celsius` 与可选 `site` |
| `BloodPressure` | `blood_pressure` 每个相关对象一对 | `systolic_mmhg`、`diastolic_mmhg` 及两个成员 |
| `StepCount`、`EnergyExpenditure`、`ActivityDistance` | `step_count`、`energy_expenditure`、`activity_distance` 区间累计 | `count` 可含小数、`kcal` 区分 active/basal、`meters` 为 walking_or_running |
| `ActivityRingSummary` | `activity_ring_summary` 来源报告日 | `move_mode`、实际与目标、时区 |
| `Sleep` | `sleep` 独立事件 | 窗口依据、已观测时长、覆盖、阶段和评估 ID |
| `SleepStageInterval` | `sleep_stage_interval` 独立阶段 | 绝对起止时间、可空偏移、时长、原生分类与方法 |
| `SleepEpisode` | 一段睡眠，包含主睡眠和小睡 | 开始/结束、在床时长、睡眠时长、各阶段时长、睡眠类型 |
| `SleepAssessment` | 独立的 sleep_assessment，关联事件、episode 或来源日期 | 睡眠效率及来源定义的评估分数 |
| `WorkoutSession` | 一次训练 | 起止时间、活动类型、可空 active_duration_seconds、距离、能量及关联心率 |
| `DailyActivity` | 来源语义明确的自然日活动汇总 | 步数、活动能量、总能量、中/高强度时长 |
| `PhysiologicalCycle` | 不一定等于自然日的生理周期 | 起止时间、是否结束、关联睡眠、周期负荷 |
| `RecoveryAssessment` | 自然日或生理周期的恢复评估 | 关联周期/睡眠、来源定义的恢复分数及评估状态 |
| `Observation` | 有测量语义的标量；点值或时间区间统计 | 步数、HRV、SpO₂、呼吸率、皮温、体温偏差、体重、VO₂max、心血管年龄 |
| `HeartRate` | 点采样、区间单值或窗口统计 | `heart_rate`，单位 bpm |
| `HeartRateEstimate` | 结合行为得出的心率估计 | `heart_rate_estimate`，单位 bpm |
| `SignalSeries` | 明确采样方法和时间轴的序列元信息 | 指标、采样间隔/不规则时间戳、样本数、有效区间 |
| `SignalSample` | 序列中的数值/分类采样 | 时间、值、单位、质量；睡眠阶段也可作为分类序列 |
| `WellbeingAssessment` | 压力、恢复力等平台评估 | 评估区间、平台特有评分与分级、有效状态 |
| `MindfulnessSession` | 冥想等非运动练习 | 类型、开始/结束、关联测量 |
| `Annotation` | 用户标签、增强标签与备注事件 | 时间区间、统一标签编码、原始标签及来源 |
| `RestPeriod` | 休息模式区间 | 开始/结束、理由、上游修改状态 |
| `SleepRecommendation` | 睡眠需求和时间建议 | 目标区间、建议时长、来源算法及状态 |

设备电量、设备配置、连接状态、授权与同步任务不伪装成身体健康指标。Language 可分别定义 `DeviceSnapshot`、`DeviceObservation` 和运行契约，它们仍只有公共定义；平台私有未知配置完整保留在渠道模型及归档。

注册资源的完整响应先进入渠道模型。字段清单区分已映射字段、只保留在渠道的字段和运行元数据。

### 心率采样、统计与行为估计

两种负载的 bpm 值均为有限非负数，允许零和小数。时间边界带时区，按实际时刻比较。整合器根据来源证据选择以下 `HeartRate.kind`，采集时间和记录更新时间不能补作边界。

- `point` 只填 `bpm` 和 `start`。来源同起止点应先归一为单个时间点。
- `interval_value` 在正时长区间内保留一个 `bpm` 样本，例如 Apple 合并的同值样本。
- `window_summary` 留空 `bpm`，至少提供一项统计。默认 `window_open=False`，要求 `start < end`。只有来源明确仍在进行的窗口（如 WHOOP 当前周期）可设为真，仅填开始时间和已报告统计。

同组统计的 `minimum_bpm` 不超过 `maximum_bpm`，`mean_bpm` 和 `median_bpm` 分别满足已知的上下界。Oura 睡眠均值、HealthKit 查询均值和 Garmin 两分钟均值都用 `mean_bpm`，粒度和算法留在来源证据中。缺项保留空值及 `field_states`。无法归类的窗口代表值用 `representative_bpm`，可单独提供或与标准统计并存，独立于其上下界。多个独立代表值按来源身份和稳定子键分条保存。

`HeartRateEstimate` 记录来源明确报告或系统实际计算的 `resting` 或 `walking` 行为结果（`behavior` 和 `bpm`）。可用观察点、正时长窗口、`reporting_date` 或行为事件定位。有结束时间就必须有更早的开始时间。Garmin 日静息结果可只带日期，七日滚动结果另填 `lookback_days=7`。跨度只接受来源明确给出的正整数，不能推算边界。

整合器选择睡眠、运动或生理周期等行为事件。仅靠事件定位时，`Projection` 要求 `relations` 中至少一条 `assessment_of` 的目标具有非空 `source`、`resource` 和 `upstream_id`，无需资源白名单或查库。`derived_from` 只标记输入证据。采样时的静止或步行状态保留在来源证据中，评分贡献项保留评分语义，心率数组中的有效样本逐点写入 `HeartRate`，空位保留在渠道证据中。HRV、运动计数和分类信号仍用 `SignalSeries`。

## 3. 每个实体的公共信封

```text
HealthRecord<T>
  entity_id: str                   # 统一活数据的稳定标识
  account_id: str                  # 数据所属账户 ID
  entity_type: str
  schema_version: str
  revision: int                    # 统一活数据的修订
  start: ISO timestamp?           # 规范化后的 UTC 事件开始时间
  end: ISO timestamp?
  reporting_date: ISO date?
  processing_state: complete | provisional | pending | unscorable
  payload: T                       # Language 中的强类型实体
  field_states: map<FieldPath, FieldState>
  provenance: source evidence and field lineage
```

原始日期和时间偏移保存在来源证据中。报告日期用于展示和筛选，统一记录身份由来源记录 ID 和稳定子键确定。渠道整合器及规则版本记录在血缘中，撤回状态由关联查询提供。

同一统一字段在 API、报告、导出和缓存中保持一致含义。存储列和派生物化视图是投影，不再人工定义另一份业务字段字典。

### 账户档案与证据

`health.profile(account_id='self')` 在同一读取快照内返回 `account_id`、`data_revision`、`profile` 和 `fields`。字段为 `height_m`、`weight_kg`、`body_mass_index`（报告值，count）、`body_fat_ratio`（0–1）、`lean_body_mass_kg`、`waist_circumference_m`、`reported_age`（直接报告的年数）、`birth_date`（公历日期）、`biological_sex` 和 `blood_type`。保留旧快照的可空 `effective_date`，新字段各用自己的 `observed_at`。

身高体重投影自动提供历史实体 ID 和候选。其余字段由 `IntegrationResult.profile` 的 `ProfileField` 提供。规则 `latest-field-v1` 按 Owner 和字段比较测量结束或快照的 UTC 时刻，点值用采样时刻。等值共同入选，异值返回空值与 conflict。每项包含 state、observed_at、evidence，生效依据见 basis。特征 explicit_null 可清空该项。unknown、unreadable 和 not_authorized 保存在 diagnostics，已有值继续生效。无报告为 not_reported。独立记录删除后按剩余候选回退。新修订替代同一记录的对应字段。

### 睡眠事件与阶段

`Sleep('in_bed')` 以在床样本为窗，`Sleep('reported')` 使用来源事件。kind 默认 unknown，明确报告可用 main 或 nap。时间统一为 UTC，原始偏移见 source_event_start/end。阶段与评估可通过 `Projection.sleep_id` 明确指向同户同连接事件。无明确关联的阶段仅在 `native_source` 可辨别、来源一致并完整落入唯一在床窗时关联。评估独立更新。失去窗口的阶段仍能查询，偏移为 null。

`sleep-union-v1` 扫描区间端点，重复段只算一次。未细分睡眠与细分重叠时采用细分。互斥细分冲突仍计睡着并集，睡醒冲突段不计入任一已观测量。gap_seconds 和 conflict_seconds 分别记缺口和冲突。coverage 为 complete、partial 或 conflict。in_bed_seconds 单独记录。observed_asleep_seconds、observed_awake_seconds 及 stage_durations 的 core、light、deep、rem、asleep_unspecified 在完整覆盖时可为零。total_sleep_seconds 优先采用来源报告，否则仅完整覆盖时计算。原始字段状态保存在 `health.explain` 的 `source_field_states`。完整覆盖推导出的时长标为 present，失去覆盖后恢复来源状态，来源未给状态时使用 not_reported。stage_ids 和 assessment_ids 可逐条解释，反向关联与冲突区间见 `health.explain` 的 sleep。每次关联读取最多 4096 项，超限回滚并保留待办。

### 样本与汇总

体征 aggregation 用 point 或明确时间窗的 mean、minimum、maximum。体温只接收绝对体温。血压的 systolic 和 diastolic 各带 PressureMember，记录同一 correlation_id、不同 member_id、转换和可选成员资源。单独成员只保留在渠道，`integration.related` 通过 pressure_members 双向定位。心率同一修订内同一 sample_group 有明细时忽略窗口汇总，训练统计由 relations 引用训练。训练活动秒数仅取报告值。

活动量保留不同设备的重叠样本，直接相加无法得到去重日总数。圆环的 reporting_date、起止时间、IANA timezone 分开保存。move_mode 为 energy 时使用 move_energy_kcal 和 move_energy_goal_kcal，为 duration 时使用 move_duration_seconds 和 move_duration_goal_seconds。exercise_duration_seconds 与 exercise_duration_goal_seconds 用秒。stand_hours 与 stand_goal_hours 为达标小时数。可空量通过 field_states 保留 unknown、explicit_null、not_reported 等状态，真实零为 present。

## 4. 统一字段、特有字段与个性化扩展

### 4.1 共性字段按语义统一

统一需要同时满足：同一现象、相同量纲、可转换单位、可比的测量方法、相同或明确兼容的时间范围。名称相似不构成合并依据。

统一单位约定：持续时间为秒，HRV 为毫秒，心率为 bpm，距离为米，质量为千克，温度为摄氏度，能量为 kcal，比例为 0–1。时间戳使用有时区的 UTC，保留来源偏移/日期；数值字段不通过命名猜单位。

每个指标定义含 `metric_id, unit, value_type, measurement_method, aggregation_kind, context, valid_range, integration_group`。例如 HRV 的 SDNN 与 RMSSD 需要区分测量方法。

### 4.2 平台特有语义使用类型化字段或原生评分

常见且语义稳定的扩展可进入统一实体。评分使用包含 `system`、`name`、范围和状态的 `Score`，以区分不同评估方法。未接入、未授权或上游暂无结果时，可空字段按相应状态表示。相同评分范围不能作为互换或求平均的依据。

### 4.3 个性化扩展也必须受定义管理

额外健康字段通过 Language 的 Python 模型或扩展类定义，明确命名空间、所属实体、类型、单位、验证及版本。定义可以直接导入并单独测试；不建立由 Engine 读取自定义规则文件、动态编译健康模型的机制，也不允许任意字典绕过类型验证。

常用稳定扩展可升级为实体的正式可空字段；语义或类型改变时新增字段或契约版本。保存必要的 schema 元信息及定义版本，以便旧数据继续解释；停用来源或应用扩展不能删除历史定义。未知平台字段保留渠道私有扩展和原始归档，并统计未映射范围。

适配器和应用分别使用这些 Python 契约完成自己的扩展，Engine 只运行注入的适配器。兼容要求见[核心契约与升级兼容规约](architecture.md#35-核心契约与升级兼容规约)。分析器在应用侧执行，其私有结果 schema 用于结论、图表和报告，不直接成为健康活数据字段。

### 4.4 空值、零值与字段存在性

空值不能仅靠 `None` 解释。`field_states` 至少区分：

| 状态 | 含义 |
| --- | --- |
| `present` | 有有效值，数值 0 也属于此状态 |
| `not_supported` | 当前来源不提供 |
| `not_authorized` | 缺少授权 |
| `not_reported` | 上游未报告 |
| `explicit_null` | 上游明确给出空值 |
| `pending` | 尚在计算 |
| `unscorable` | 上游明确不可评分 |
| `invalid` | 类型、范围或语义验证失败 |
| `not_applicable` | 对此实体不适用 |
| `conflict` | 无法按规则安全确定一个值 |

渠道模型记录所有已知及未知嵌套字段的“出现 / 缺失 / 显式 null”，数组内显式 null 与 0 也分别保留。稀疏增量中的缺失不清空已有值；权威完整快照、删除与显式 null 按资源契约处理。重放必须从完整基线和后续 patch 重建来源当前状态，不能只读最后一个不完整响应。

## 5. 跨渠道测量语义

各渠道的资源映射清单记录字段名称、单位、时间、转换依据及数据保留范围。统一层按以下规则表达相同概念：

- 时间区间统一为带时区的 UTC，保留来源偏移和报告日期。日期范围公共接口采用 `[start, end)`。日视图须给出明确的时区策略。
- 睡眠在床时长、总睡眠时长和各阶段分别建模。阶段累计只在区间互斥且字段齐备时进行，记录换算或派生公式。
- 体温绝对值与偏差使用不同指标。HRV 的 SDNN、RMSSD 与未知方法分开。点值、区间统计与累积值各有不同聚合语义。
- 训练能量、日汇总和生理周期汇总有独立上下文。未结束的周期允许缺少结束时间。原生分数及采样方法分别保留。
- 保留设备和原生产生身份供追溯。可在分析阶段以已验证的原始身份识别重复证据。

## 6. 统一活数据的整合过程

### 6.1 渠道记录、修订与统一记录身份

每个 Link 保存完整渠道对象、当前头和不可变修订。整合器通过标准入口接收一条已提交的 `ChannelRevision`，再按资源和记录特征调用领域规则。返回的每条统一输出包含稳定子键、强类型数据、字段状态与转换血缘。同一个渠道记录可以生成多条统一记录。

`channel_record_id` 是逻辑来源记录的不透明标识。它在所属账户、连接、资源和上游自然身份确定后保持稳定。`revision_id` 标识一次已提交内容修订。`entity_id` 由框架分配，通过渠道记录和子键的关联保持稳定。可纠正的时间或数值不能用作子键。上游没有稳定 ID 时，渠道必须为该资源明确定义自然身份，如时间戳与来源共同标识的点采样。

### 6.2 覆盖、撤回和幂等

- 框架按稳定子键覆盖同一来源记录的内容，新增新子键，撤回已消失的旧子键。撤回的子键再次出现时复用原实体 ID。
- 完整输出、关联、来源头、字段血缘和回执在同一核心事务中提交。同修订同版本处理回执防止重复整合。迟到旧修订不会替换较新来源头。
- 映射失败保留旧统一记录与已提交渠道数据。本地重试可继续处理；明确删除撤回该来源记录的全部旧输出。空分页只登记采集覆盖。

### 6.3 关联查询、血缘和重整合

框架提供按统一记录 ID 或渠道记录 ID 的双向关联查询，规则只可读取本次连接范围内的关联。每条统一输出保留来源修订、归档 ID、哈希、字段路径、单位转换及整合器和规则版本。`health.explain` 返回证据和字段状态；`integration.related` 返回关联及当前来源版本。

规则升级通过 `integration.reintegrate` 从渠道库分批读取当前版本，重新生成完整输出。处理沿用覆盖规则，故同一子键的统一 ID 稳定。档案字段选择与睡眠事件装配由 Engine 在同一事务完成。其他消费统计由应用负责。

## 7. 逻辑存储与上层读取

各渠道私有健康库与授权库分离。它保存渠道当前头、加密不可变修订、页回执、页序、冲突记录、切片覆盖及映射待办；授权不存放在健康表中。完整平台 payload、上游标识及游标上下文加密，最小 Owner/连接/资源索引、哈希、序号和范围可为明文。

统一核心库以 `channel_records` 保存已整合的来源头，以 `unified_records` 保存带关联索引的统一输出，以 `channel_integration_receipts` 保存版本处理回执。统一输出的所属账户、渠道记录 ID 和子键构成唯一键。归档原文留在原始归档和私有渠道库。

每个资源按窗口类型和时区独立维护连续 `collected_through` 与 `integrated_through`。完整终页及页链验证后才确认采集切片；全部对应 outbox 修订已整合才推进整合覆盖。空成功区间可计为已检查，但空响应不证明平台完整性或删除。离线恢复扫描证据、补提交渠道页、重建终页切片并重试 outbox，核心回执防止重复应用；快照不声称历史覆盖。

上层接口固定以 `HealthRecord<T>` 和查询结果契约为准，具体 SQL 表不是公开 API。公共关联查询只返回标识、状态及归档引用；归档原文不能顺手放回 `payload_json` 再让报告解析。

分析、报告及缓存由 applications 管理，默认产物位于运行根目录的 `output/<account_id>/`，不位于源码或 `data/` 中。产物元信息和缓存键包含 Owner、时间/时区、实体范围、模型/策略、输入数据与覆盖修订及模板/算法版本；应用通过 ToolChain 核对修订后决定复用或重算。Engine 不运行分析器，也不维护分析插件或通用派生依赖图。

## 8. 验收不变量

1. 新增数据源不要求报告写 `if source == ...`；只有适配器和模型定义中允许出现来源差异。
2. 任意活数据字段能定位到归档版本或明确标为用户输入/系统派生，且能解释来源、转换及整合规则。
3. 原始字段缺失、显式 null、0、待评分和无权限在映射与整合后仍可区分。
4. 同一批次重放不会重复生成事件或累计能量；来源修订后使用相同统一实体 ID 产生新 revision。
5. 清理连接时仅移除该连接的统一记录和关联，其他连接保持各自的统一记录。
6. 每个用户账户既是自己的数据 Owner，也能作为发起账户调用系统；家庭共享允许显式查询其他账户，但结果仅属于目标 Owner，`self` 始终是当前发起账户。不同 Owner 的数据即使日期和数值相同也绝不合并。
7. 已提交渠道版本足够完整且 渠道 schema 与整合器兼容时，无需网络即可恢复统一投影；渠道也需重建时依赖匹配归档。缺证据或密钥准确报告限制，不能重置既有数据。
8. 映射失败不抹除已采集渠道数据，采集覆盖可领先于整合覆盖；严格串行分页和磁盘 outbox 使内存不随历史页数增长。
