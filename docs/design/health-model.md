# 统一健康数据模型与整合规则

状态：渠道与统一模型的设计约束。配合[分层架构](architecture.md)及[已批准 Oura 同步方案](../superpowers/specs/2026-12-09-oura-sync-design.md)阅读；实际已实现类型和限制见[运行能力](runtime.md)。Oura 负责本轮接入；WHOOP、Apple Health 仅提供模型设计输入，连接器尚未实现。模糊匹配、人工整合及高级策略是后续目标。

本文用词统一遵照[项目名词表](../glossary.md)；实体及字段的可执行定义仍由 Language 提供，流程与存储边界以[架构设计](architecture.md)为准。

## 1. 渠道模型与统一模型

“统一”指业务字段、语义、验证和查询契约统一，不要求睡眠、运动、采样、评估都塞进一条大记录，也不要求把含义不同的两个评分改成一个数字。

Language 通过运行时导入的 Python 模型、接口和验证函数定义健康实体与基础类型；各渠道整合器将单条渠道记录转换为这些类型，Engine 保存统一记录和来源关联。上层只查询统一活数据，不出现 `OuraSleep`、`WhoopSleep` 两种上层业务实体，也不解析平台原始 JSON。

系统持久化两类业务模型：每个 Link 私有的完整渠道模型，以及 Language 定义、供应用读取的统一模型。渠道模型保存原始字段名、数值、单位、嵌套结构、对象关系、未知枚举和私有扩展，不以当前 mapper 能力裁剪字段。原始加密归档另作为准确字节及获取上下文的证据，不能替代渠道模型；授权 schema 仍是 Link 私有控制状态。

强制顺序为归档 → 渠道事务（修订、页回执及 outbox）→ 渠道整合器读取已提交修订 → 统一记录、关联及回执事务 → outbox 确认。采集成功与统一整合成功分别持久化。新模型不以旧两指标 Observation、旧渠道接口或旧健康库兼容为约束；保留 Accounts、调用者选择、授权绑定和凭据，旧健康状态不能被自动删除。

## 多账户归属

`Account` 是系统使用者的统一账户，通常对应现实中的一位家庭成员；同一账户既独立关联渠道，又是统一健康数据的 Owner，也以自身身份发起消费数据的请求。系统原生支持多个用户账户，不另建与账户分离的调用者或 Owner 账户。其不可变 `account_id` 同时用于账户身份引用与健康数据归属，但不是身份认证凭据或平台用户 ID。账户定义及管理边界见[架构设计的用户账户章节](architecture.md#5-账户与连接)。`HealthProfile` 是关联账户的健康资料，不是另一种身份。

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

设备电量、设备配置、连接状态、授权与同步任务不伪装成身体健康指标。Language 可分别定义 `DeviceSnapshot`、`DeviceObservation` 和运行契约，它们仍只有公共定义；平台私有未知配置完整保留在渠道模型及归档。

Oura 全部 19 个普通 usercollection 资源必须先完整进入渠道模型，再明确分类为“映射到统一实体 / 渠道已保存但统一解释暂不支持 / 非健康元数据”。完整采集不等于每个字段都有统一对应，也不承诺平台未返回或未授权的数据。WHOOP 和 Apple Health 的未来接入另行实现，不承诺公开接口未提供的连续信号或设备能力。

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

### 4.1 共性字段按语义统一

统一需要同时满足：同一现象、相同量纲、可转换单位、可比的测量方法、相同或明确兼容的时间范围。名称相似不构成合并依据。

统一单位约定：持续时间为秒，HRV 为毫秒，心率为 bpm，距离为米，质量为千克，温度为摄氏度，能量为 kcal，比例为 0–1。时间戳使用有时区的 UTC，保留来源偏移/日期；数值字段不通过命名猜单位。

每个指标定义含 `metric_id, unit, value_type, measurement_method, aggregation_kind, context, valid_range, integration_group`。例如睡眠平均心率、夜间最低心率和静息心率使用不同指标/统计语义，不能相互填空。

### 4.2 平台特有语义使用类型化字段或原生评分

常见且语义稳定的平台特有字段进入统一实体；评分用带 `system`、`name`、原生范围及状态的 `Score` 表达，避免把不同平台算法混成一个数字。下列是语义示例，具体字段以可执行类型为准：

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

## 5. Oura / WHOOP / Apple Health 语义边界

下表用于冻结首期映射语义，不代表平台所有字段已经完成映射。各资源完整映射清单作为适配器交付物，覆盖已知字段与未知字段的渠道保存及统一解释状态。WHOOP/Apple 示例是模型测试依据，不代表连接器实现。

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

来源依据：Oura 的字段与单位参照仓库 `docs/oura-api/openapi.json` 和[官方 v2](https://cloud.ouraring.com/v2/docs)。WHOOP 参照 [Sleep](https://developer.whoop.com/docs/developing/user-data/sleep/)、[Recovery](https://developer.whoop.com/docs/developing/user-data/recovery/)、[Workout](https://developer.whoop.com/docs/developing/user-data/workout/)、[Cycle](https://developer.whoop.com/docs/developing/user-data/cycle/)。这些差异说明为何不能做纯字段改名映射。

Apple Health 的未来接入保留 HealthKit source revision、device、原生产生应用、外部/sync ID、category 和 correlation。HRV SDNN 与 WHOOP RMSSD、Oura 未确认方法分别标识；在床区间可以覆盖睡眠阶段，不能相加为总睡眠。WHOOP 未结束 cycle 允许缺 end，cycle 能量/步数不能标成自然日汇总；Oura 温度偏差允许负值，与绝对皮温分属不同指标。Apple 导入的 Oura/WHOOP 副本保留为独立统一记录。可靠的原始身份可支持分析阶段识别重复证据。

时间范围 API 统一为区间语义 `[start, end)`；日期命令行中的结束日期可按用户习惯包含当日，由 applications/cli 转换为 Language 定义的明确 `DateRange` 后交给 ToolChain。按某个时区生成自然日视图时必须传入/固定该策略；不能把 WHOOP cycle strain 相加当成日 strain。

## 6. 统一活数据的整合过程

### 6.1 渠道记录、修订与统一记录身份

每个 Link 保存完整渠道对象、当前头和不可变修订。整合器通过标准入口接收一条已提交的 `ChannelRevision`，再按资源和记录特征调用领域规则。返回的每条统一输出包含稳定子键、强类型数据、字段状态与转换血缘。每个统一记录只有一条来源渠道记录，同一个渠道记录可以生成多条统一记录。

`channel_record_id` 是逻辑来源记录的不透明标识。它在所属账户、连接、资源和上游自然身份确定后保持稳定。`revision_id` 标识一次已提交内容修订。`entity_id` 由框架分配，通过渠道记录和子键的关联保持稳定。可纠正的时间或数值不能用作子键。上游没有稳定 ID 时，渠道必须为该资源明确定义自然身份，如时间戳与来源共同标识的点采样。

### 6.2 覆盖、撤回和幂等

- 框架按稳定子键覆盖同一来源记录的内容，新增新子键，撤回已消失的旧子键。撤回的子键再次出现时复用原实体 ID。
- 不同渠道记录各自保有统一记录，即使时间、数值或原生产生身份相同。渠道整合不混合字段，也不跨记录求和。
- 完整输出、关联、来源头、字段血缘和回执在同一核心事务中提交。同修订同版本处理回执防止重复整合。迟到旧修订不会替换较新来源头。
- 映射失败保留旧统一记录与已提交渠道数据。本地重试可继续处理；明确删除撤回该来源记录的全部旧输出。空分页只登记采集覆盖。

### 6.3 关联查询、血缘和重整合

框架提供按统一记录 ID 或渠道记录 ID 的双向关联查询，规则只可读取本次连接范围内的关联。每条统一输出保留来源修订、归档 ID、哈希、字段路径、单位转换及整合器和规则版本。`health.explain` 返回证据和字段状态；`integration.related` 返回关联及当前来源版本。

规则升级通过 `integration.reintegrate` 从渠道库分批读取当前版本，重新生成完整输出。处理沿用覆盖规则，故同一子键的统一 ID 稳定。跨记录的统计和选取属于消费分析。

## 7. 逻辑存储与上层读取

Oura 的私有健康库位于 `data/providers/oura/health.sqlite3`，与 `auth.sqlite3` 分离。它保存渠道当前头、加密不可变修订、页回执、页序、冲突记录、切片覆盖及映射待办；授权不存放在健康表中。完整平台 payload、上游标识及游标上下文加密，最小 Owner/连接/资源索引、哈希、序号和范围可为明文。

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
