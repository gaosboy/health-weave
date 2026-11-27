# 统一健康数据模型与整合规则

更新日期：2026-11-26。状态：目标模型评审草案。配合[分层架构](multi-source-architecture.md)阅读；[旧实施计划](../../superpowers/plans/2026-11-14-multi-source-refactor.md)已过时，仅供历史参考。

本文用词统一遵照[项目名词表](../../glossary.md)；实体及字段的可执行定义仍由 Language 提供，流程与存储边界以[架构设计](multi-source-architecture.md)为准。

## 1. 只有一份健康模型

“统一”指业务字段、语义、验证和查询契约统一，不要求睡眠、运动、采样、评估都塞进一条大记录，也不要求把含义不同的两个评分改成一个数字。

Language 通过运行时导入的 Python 模型、接口和验证函数定义健康实体与基础类型；Adapter-link 将各平台记录映射为这些类型的候选，Engine 编排 Adapter-merge 整合并保存同样的实体类型。上层只查询统一活数据，不出现 `OuraSleep`、`WhoopSleep` 两种上层业务实体，也不解析平台原始 JSON。

平台原始归档及平台账号/授权 schema 是明确例外：它们是适配器私有协议或基础设施数据，不是健康活数据模型。

## 多账户归属

`Account` 是系统使用者的统一账户，通常对应现实中的一位家庭成员；同一账户既独立关联渠道，又是统一健康数据的 Owner，也以自身身份发起消费数据的请求。系统原生支持多个用户账户，不另建与账户分离的调用者或 Owner 账户。其不可变 `account_id` 同时用于账户身份引用与健康数据归属，但不是身份认证凭据或平台用户 ID。账户定义及管理边界见[架构设计的用户账户章节](multi-source-architecture.md#5-账户与连接)。`HealthProfile` 是关联账户的健康资料，不是另一种身份。

每个 `HealthRecord<T>`、健康资料快照、序列及样本、派生结果和字段血缘均必须关联真实 `account_id`；渠道授权记录、连接索引、归档清单、同步任务和报告也记录同一账户 ID。来源对象键中的 `connection_id` 必须能唯一解析到一个账户；写入或查询时验证账户与连接归属一致。有关联账户不一致、无账户或账户已删除的数据不得进入活数据，需标记异常并处理。

请求上下文 `RequestContext.actor_account_id` 表示发起账户，操作参数和健康数据中的 `account_id` 表示目标 Owner，两者都引用同一账户模型。首期家庭共享维护允许两者不同；省略目标或使用 `self` 时指发起账户，显式操作家人数据不切换发起身份。任务固定保存两者，客户端和后台执行器不成为新的用户身份。查询范围、事件匹配、整合、重放、缓存和删除仍按 Owner 限定，不能跨 Owner 混合数据。

`HealthRecord<T>`、连接、归档和分析结果中的 `account_id` 始终是 Owner，不因协助操作而改为调用者。发起账户记录在操作上下文及任务中；删除账户按 Owner 清理数据，不删除它曾协助操作的其他账户数据。独立调用和数据归属使用同一账户，安全追踪所需的两种角色引用不构成第二套账户。

## 2. 实体集合

| 实体 | 粒度与用途 | 主要字段示例 |
| --- | --- | --- |
| `HealthProfile` | 用户账户关联的健康资料快照，不另建账户身份 | 有效区间、身高、已报告的年龄/生理性别；不从年龄反推生日 |
| `SleepEpisode` | 一段睡眠，包含主睡眠和小睡 | 开始/结束、在床时长、睡眠时长、各阶段时长、睡眠类型 |
| `SleepAssessment` | 对睡眠的评估；关联 episode 或来源定义的日期 | 睡眠效率、Oura 睡眠分数、WHOOP sleep performance/consistency 等 |
| `WorkoutSession` | 一次训练 | 起止时间、统一运动类型、距离、能量、平均/最大心率、心率区间 |
| `DailyActivity` | 来源语义明确的自然日活动汇总 | 步数、活动能量、总能量、中/高强度时长 |
| `PhysiologicalCycle` | 不一定等于自然日的生理周期 | 起止时间、是否结束、关联睡眠、WHOOP strain |
| `RecoveryAssessment` | 自然日或生理周期的恢复评估 | 关联周期/睡眠、Oura readiness、WHOOP recovery、评估状态 |
| `Observation` | 有测量语义的标量；点值或时间区间统计 | 心率、HRV、SpO₂、呼吸率、皮温、体温偏差、体重、VO₂max、心血管年龄 |
| `SignalSeries` | 明确采样方法和时间轴的序列元信息 | 指标、采样间隔/不规则时间戳、样本数、有效区间 |
| `SignalSample` | 序列中的数值/分类采样 | 时间、值、单位、质量；睡眠阶段也可作为分类序列 |
| `WellbeingAssessment` | 压力、恢复力等平台评估 | 评估区间、平台特有评分与分级、有效状态 |
| `MindfulnessSession` | 冥想等非运动练习 | 类型、开始/结束、关联测量 |
| `Annotation` | 用户标签、增强标签与备注事件 | 时间区间、统一标签编码、原始标签及来源 |
| `RestPeriod` | 休息模式区间 | 开始/结束、理由、上游修改状态 |
| `SleepRecommendation` | 睡眠需求和时间建议 | 目标区间、建议时长、来源算法及状态 |

设备电量、设备配置、连接状态、授权与同步任务不伪装成身体健康指标。Language 可分别定义 `DeviceSnapshot`、`DeviceObservation` 和运行契约，它们仍只有公共定义；平台私有未知配置仅在归档保留。

当前 Oura 各资源都必须有“映射到实体 / 已归档但暂不支持业务映射 / 非健康元数据”的明确分类。WHOOP 首期覆盖其公开资源，不承诺公开 API 未提供的连续信号或设备能力。

## 3. 每个实体的公共信封

```text
HealthRecord<T>
  entity_id: UUID                  # 统一活数据的稳定标识，不等于平台 ID
  account_id: UUID                  # 数据 Owner 的用户账户 ID；不是本次发起账户
  entity_type: str
  schema_version: str
  revision: int                    # 统一活数据本身的修订
  lifecycle: active | deleted
  event_start_at: UTC datetime?     # 来源事件发生时间，不是抓取时间
  event_end_at: UTC datetime?
  reporting_date: date?             # 仅用于日期实体或明确的日期归属策略
  timezone_name: str?               # 仅在来源确实提供或账户策略明确指定时填写
  utc_offset_seconds: int?          # 不能从偏移量推断 IANA 时区
  processing_state: complete | provisional | pending | unscorable
  payload: T                       # Language 中的强类型实体
  field_states: map<FieldPath, FieldState>
  provenance: map<FieldPath, FieldLineage>
  integration_policy_version: str
  updated_at: UTC datetime
```

内部来源关联保存每一来源的原始日期、偏移与平台标识，统一记录本身不能用其中一个值覆盖掉其他来源差异。日历实体的 `date` 是该实体的主键维度之一；跨日事件的日期归属通过显式报告策略计算。

同一统一字段在 API、报告、导出和缓存中保持一致含义。存储列和派生物化视图是投影，不再人工定义另一份业务字段字典。

## 4. 统一字段、特有字段与个性化扩展

### 4.1 共性字段按语义合并

统一需要同时满足：同一现象、相同量纲、可转换单位、可比的测量方法、相同或明确兼容的时间范围。名称相似不构成合并依据。

统一单位约定：持续时间为秒，HRV 为毫秒，心率为 bpm，距离为米，质量为千克，温度为摄氏度，能量为 kcal，比例为 0–1。时间戳使用有时区的 UTC，保留来源偏移/日期；数值字段不通过命名猜单位。

每个指标定义含 `metric_id, unit, value_type, measurement_method, aggregation_kind, context, valid_range, integration_group`。例如睡眠平均心率、夜间最低心率和静息心率使用不同指标/统计语义，不能相互填空。

### 4.2 平台特有字段直接保留可空字段

常见且语义稳定的平台特有字段直接进入统一实体，采用带来源前缀的可空字段。例如：

```text
SleepAssessment
  sleep_efficiency_ratio: number?
  oura_sleep_score: number?
  whoop_sleep_performance_ratio: number?
  whoop_sleep_consistency_ratio: number?

RecoveryAssessment
  oura_readiness_score: number?
  whoop_recovery_score: number?
  whoop_user_calibrating: bool?

PhysiologicalCycle
  whoop_strain_score: number?
```

未接对应平台、未授权或上游暂未产出时允许为空。Oura readiness 与 WHOOP recovery 保留原生评分语义，不能因同为 0–100 就互相替代或求平均。来源前缀表达指标算法的特有性质，不表示这是一份平台私有的上层模型。

### 4.3 个性化扩展也必须受定义管理

额外健康字段通过 Language 的 Python 模型或扩展类定义，明确命名空间、所属实体、类型、单位、验证及版本。定义可以直接导入并单独测试；不建立由 Engine 读取自定义规则文件、动态编译健康模型的机制，也不允许任意字典绕过类型验证。

常用稳定扩展可升级为实体的正式可空字段；语义或类型改变时新增字段或契约版本。保存必要的 schema 元信息及定义版本，以便旧数据继续解释；停用来源或应用扩展不能删除历史定义。未知平台字段保留原始归档并统计未映射范围。

适配器和应用分别使用这些 Python 契约完成自己的扩展，Engine 只运行注入的适配器。兼容要求见[核心契约与升级兼容规约](multi-source-architecture.md#35-核心契约与升级兼容规约)。分析器在应用侧执行，其私有结果 schema 用于结论、图表和报告，不直接成为健康活数据字段。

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
| `invalid` | 类型、范围或语义验证失败 |
| `not_applicable` | 对此实体不适用 |
| `conflict` | 无法按规则安全确定一个值 |

来源归档及候选还记录字段是“出现 / 缺失 / 显式 null”。稀疏增量中的缺失不清空已有值；权威完整快照、删除与显式 null 按资源契约处理。重放必须从完整基线和后续 patch 重建来源当前状态，不能只读最后一个不完整响应。

## 5. Oura / WHOOP 关键映射示例

下表用于冻结首期映射语义，不代表平台所有字段已经完成映射。各资源完整映射清单作为适配器交付物，覆盖已知字段与未知字段归档。

| 统一概念 | Oura | WHOOP v2 | 处理规则 |
| --- | --- | --- | --- |
| 睡眠区间 | `bedtime_start/end` | `start/end` | 转 UTC；保留来源偏移 |
| 在床时长 | `time_in_bed` | `stage_summary.total_in_bed_time_milli` | WHOOP 毫秒除以 1000；秒值允许小数，不截断 |
| 深睡时长 | `deep_sleep_duration` | `total_slow_wave_sleep_time_milli` | 统一秒数；保留平台阶段识别方法 |
| 总睡眠时长 | `total_sleep_duration` | 有效的 light/slow-wave/REM 阶段时长 | WHOOP 由完整阶段之和计算；缺阶段或未评分时不伪造值，并记录派生公式 |
| 睡眠评分 | daily sleep 的 `score` | sleep performance / consistency | 不同评估分别入可空字段，不强行合成一个 sleep score |
| HRV | sleep 的 `average_hrv` | recovery 的 `hrv_rmssd_milli` | 通用指标保留方法与上下文；未确认 Oura 测量方法时不能当作与 WHOOP RMSSD 可直接互换 |
| 体温 | readiness 的 `temperature_deviation` | recovery 的 `skin_temp_celsius` | 分别是偏差与绝对皮温，使用不同 metric_id |
| 训练能量 | workout 的 `calories`，kcal | workout 的 `kilojoule` | WHOOP 除以 4.184；不能与日总能量混合 |
| 时间粒度 | `day` 日汇总与独立事件 | cycle 及关联 sleep/recovery | 保留 `PhysiologicalCycle`，不强改成自然日 |
| 评分状态 | 依据字段/资源语义 | `SCORED/PENDING_SCORE/UNSCORABLE` | 映射为统一 processing_state，pending 进入后续刷新 |

来源依据：Oura 的字段与单位参照仓库 `docs/openapi-1.43.json` 和[官方 v2](https://cloud.ouraring.com/v2/docs)。WHOOP 参照 [Sleep](https://developer.whoop.com/docs/developing/user-data/sleep/)、[Recovery](https://developer.whoop.com/docs/developing/user-data/recovery/)、[Workout](https://developer.whoop.com/docs/developing/user-data/workout/)、[Cycle](https://developer.whoop.com/docs/developing/user-data/cycle/)。这些差异说明为何不能做纯字段改名映射。

时间范围 API 统一为区间语义 `[start, end)`；日期命令行中的结束日期可按用户习惯包含当日，由 applications/cli 转换为 Language 定义的明确 `DateRange` 后交给 ToolChain。按某个时区生成自然日视图时必须传入/固定该策略；不能把 WHOOP cycle strain 相加当成日 strain。

## 6. 统一活数据的整合过程

Engine 负责选择和编排 Adapter-link 与 Adapter-merge、准备候选快照、控制并发和提交事务；下述事件匹配、选源和冲突规则由独立的 Adapter-merge 实现。各合并适配器使用 Language 统一模型，不访问平台凭据或直接写活数据库。

### 6.1 来源身份与对象身份

来源对象键为 `(source, connection_id, resource, upstream_id)`。上游 ID 作为不透明字符串处理，不能假设所有平台都使用 UUID 或都使用整数。一个响应可映射出多个实体/序列，派生子键必须包含稳定的路径和语义。

`entity_id` 是系统分配的事件/实体标识，与优先来源无关。选择 Oura 或 WHOOP 不能让同一次训练的统一 ID 反复变化。

来源关联索引记录来源对象键、归档最新有效引用、统一实体分组和状态；它没有平台健康字段副本，不是一套来源活数据模型。规则变更时用该索引定位归档并重新映射。

### 6.2 先匹配事件，再挑选字段

- 同一来源内以稳定上游 ID 更新，不按日期覆盖整个类型。
- 跨来源在同一账户、同一实体类型下做匹配。睡眠/训练使用起止时间、重叠比例、来源类型和设备信息；日期只能作为候选检索条件。
- 每天多次训练、多段小睡、连续训练不得仅因同日或相近时间自动合并。多候选或不确定匹配保留独立实体，并标记 `possible_duplicate`。
- 默认自动匹配采用版本化保守规则：睡眠区间交并比至少 0.8 且开始/结束各相差不超过 30 分钟；训练需运动大类一致、区间交并比至少 0.8 且边界各相差不超过 5 分钟。任一字段缺失或存在多重匹配就不自动合并。
- 以上阈值是本系统初始工程策略，不是平台准确度承诺。允许用户覆写、显式合并和拆分；每次操作必须留记录并可重建。
- 日期汇总只有在日期、时区归属与统计定义兼容时才进入同一分组。cycle 和日汇总始终是不同类型，不靠日期“去重”。

### 6.3 选源与一致性

默认不宣称任何设备更准确。没有用户优先级时：先满足可比语义、有效评分与数据完整性；相同质量时保留已有有效选择避免抖动；首次仍平局按稳定来源键确定，并在血缘中标记使用了回退顺序。

用户策略可按账户、实体、指标和有效时间配置来源优先级与回退条件。覆盖优先级为“账户+指标 > 账户+实体 > 全局”；同一层重复配置或循环回退在加载时拒绝。

策略参数用 Language 的 Python 类型表达，算法在 Merge 的 Python 实现中完成，例如：

```python
policy = IntegrationPolicy(
    policy_id="personal",
    version=1,
    account_id=owner_account_id,  # 保存时固定实际 Owner，不持久依赖 self
    priorities={
        ("sleep_episode", "sleep_stage_bundle"): ("oura", "whoop"),
        ("workout_session", "workout_measurement_bundle"): ("whoop", "oura"),
    },
    fallback_on_missing=True,
    fallback_on_invalid=True,
)
```

这是待实现类型的参数示例，不是默认设备准确度排序。普通设置可以保存同等的参数值，但不引入新的条件表达式或规则解释器。

`integration_group` 是重要边界：睡眠总时长、阶段与区间等相互约束的字段作为一致性组选择，训练区间与距离/能量按测量定义成组；不拼出“Oura 总时长 + WHOOP 各阶段”的假记录。来源特有评分可同时保留，但各自关联原评估对象与来源。独立标量可以按指标选源，前提是方法、上下文与时间范围相容。

同一事件的时长、距离、能量、步数不跨来源相加；非线性 strain 与设备专有评分不自动平均。若用户需要自定义综合指标，必须定义新的派生指标、算法版本和输入血缘。

### 6.4 选取结果必须可解释

```text
FieldLineage
  evidence[]:
    source, connection_id, resource, upstream_id
    archive_id, payload_hash, source_revision?
    json_pointer / byte_reference
  mapper_version
  merge_adapter_id, merge_adapter_version
  transformation_id?               # 例如 milliseconds_to_seconds / sum_sleep_stages
  policy_id, policy_version
  decision_reason                  # primary / fallback / manual / unresolved 等
  integration_group
  archive_availability              # available / expired / purged
```

`explain(entity_id, field)` 返回选中证据、规则及未选候选的安全摘要；需要查看健康值或原始载荷时走显式诊断访问。修正映射与策略后，重整合产生新活数据 revision，保留可追溯修订记录。

### 6.5 规则变化、源删除与重放

1. 用归档版本和对象关联索引确定影响范围。
2. 对每一来源构建最新有效状态，排除明确 tombstone 和过期权限策略不允许的输入。
3. 重新生成规范化候选，重新执行匹配和选源，原子更新活数据、字段血缘与修订。
4. 规则变更先生成 dry-run 差异，再按明确任务应用；旧策略仍可复算，不原地改写历史计算依据。
5. 主来源删除时按策略回退到其他有效来源；没有有效候选则统一实体标记删除或相应字段变为空并标明原因。
6. 新来源覆盖、源数据修订、归档 replay、账户绑定变更、用户合并/拆分都通过相同管线。不得因重放把旧版本覆盖到较新的来源状态。

## 7. 逻辑存储与上层读取

建议健康库的逻辑表：

- `accounts`、`record_groups`、`source_record_links`：账户、稳定实体分组和归档定位。
- 各实体活数据表，如 `sleep_episodes`、`workout_sessions`、`observations`；扩展字段可用受 Python 模型验证的 JSON 列，常用字段按查询需要建立列和索引。
- `field_lineage`、`entity_revisions`、`integration_policies`、`manual_overrides`：血缘、版本化规则和人工修正。
- `signal_series`、`signal_samples`：大体量序列独立存储，避免将高频数据复制进日汇总。
- `ingestion_receipts`、`data_revisions`：幂等回执与账户的数据/覆盖修订。

上层接口固定以 `HealthRecord<T>` 和查询结果契约为准，具体 SQL 表不是公开 API。`source_record_links` 只保存标识、状态及归档引用；归档原文不能顺手放回 `payload_json` 再让报告解析。

分析、报告及缓存由 applications 管理，默认产物位于运行根目录的 `output/<account_id>/`，不位于源码或 `data/` 中。产物元信息和缓存键包含 Owner、时间/时区、实体范围、模型/策略、输入数据与覆盖修订及模板/算法版本；应用通过 ToolChain 核对修订后决定复用或重算。Engine 不运行分析器，也不维护分析插件或通用派生依赖图。

## 8. 验收不变量

1. 新增数据源不要求报告写 `if source == ...`；只有适配器和模型定义中允许出现来源差异。
2. 任意活数据字段能定位到归档版本或明确标为用户输入/系统派生，且能解释方法与选源规则。
3. 原始字段缺失、显式 null、0、待评分和无权限在映射与整合后仍可区分。
4. 同一批次重放不会重复生成事件或累计能量；来源修订后使用相同统一实体 ID 产生新 revision。
5. 关闭优先来源后可从其他来源重新生成活数据，且不从被删除源“复活”数值。
6. 每个用户账户既是自己的数据 Owner，也能作为发起账户调用系统；家庭共享允许显式查询其他账户，但结果仅属于目标 Owner，`self` 始终是当前发起账户。不同 Owner 的数据即使日期和数值相同也绝不合并。
7. 归档足够完整且 schema/mapper/策略版本仍可用时，可重建统一活数据；归档已清理时准确报告不能重放的范围。
