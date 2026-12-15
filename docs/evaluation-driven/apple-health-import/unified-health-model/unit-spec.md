# 统一健康模型升级规格（v3.1，已确认）

单元 `unified-health-model`。派发基线为 `1d03bfad143821de26ff9412f0edb29d18b82ba4`，起始工作区干净。按[需求](../request.md)为 Apple Health 扩展统一模型和公开查询。先完成独立的模型与查询验收，再把提交交给[接收服务单元](../apple-health-service/unit-spec.md)。更新[统一健康模型设计](../../../design/health-model.md)、实体清单、词汇表及相关查询说明。Oura 整合器、旧健康库迁移及对旧投影的兼容工作属于后续任务。

## Account 归属

每条 `HealthRecord<T>`、`HealthProfile`、`Sleep`、独立睡眠阶段、体测和评估恰有一个 `account_id`。可独立查询的实体通过公共信封返回 Owner。档案字段证据、睡眠成员关系与派生汇总继承所属记录的 Owner，关系两端和计算输入必须属于同一账户。新增持久模型的主键、外键或写入校验须约束这条关系，账户归属参与自然键与关联查找。从来源修订生成的记录在 Engine 验证连接归属后继承同一 `account_id`。`self` 解析为当前调用者，显式操作家人账户时始终保留该家人的 Owner。 [统一模型的多账户归属](../../../design/health-model.md#多账户归属)

## 健康档案

`HealthProfile` 是以 `account_id` 唯一标识、独立保存的账户健康档案。首批身体指标各有显式字段，分别接收 HealthKit 的数量样本和特征。字段值、状态、生效依据、`observed_at` 及来源证据随该字段更新。`BodyHeight` 和 `BodyWeight` 测量实体用于公开历史。其他档案指标也保留按来源修订索引的候选值，供撤回回退和解释使用。 [HealthKit 身体测量类型](https://developer.apple.com/documentation/healthkit/data-types) · [HealthKit 特征](https://developer.apple.com/documentation/healthkit/about-the-healthkit-framework)

| 独立档案字段 | HealthKit 来源及表示 |
| --- | --- |
| `height_m`、`weight_kg` | 分别来自 `height` 和 `bodyMass`。单位归一到米或千克，值为有限正数。同步保存对应 `BodyHeight` / `body_height` 和 `BodyWeight` / `body_weight` 测量实体。 |
| `body_mass_index` | 来自 `bodyMassIndex` 的已报告指数。以有限正数保存，保留 HealthKit `count` 单位证据。身高或体重更新时只更新其自身字段。 [HealthKit BMI](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/bodymassindex) |
| `body_fat_ratio`、`lean_body_mass_kg`、`waist_circumference_m` | 分别来自 `bodyFatPercentage`、`leanBodyMass` 和 `waistCircumference`。体脂为 `[0, 1]` 比例。去脂体重、腰围分别为有限正数的千克、米。 [HealthKit 百分比单位](https://developer.apple.com/documentation/healthkit/hkunit/percent%28%29) |
| `birth_date`、`biological_sex`、`blood_type` | 来自各自的特征快照。出生日期按公历日期存储，枚举值保留血缘，显式空、未知和不可读分别表达。`reported_age` 继续表示来源直接报告的年龄。 |

- 已提交渠道修订提供有类型约束的字段证据。Engine 按 Owner 与属性名索引候选并单独更新受影响字段。候选、当前档案、统一测量和整合回执在同一核心事务中提交。来源撤回、连接清理与离线重整合按相同规则重建受影响字段。并发提交的不同字段各自更新。
- 每个当前测量字段取最近一次有效测量，按样本结束的实际时刻排序。补传旧测量只增加历史。删除当前来源记录后回退到仍有效的前一个候选。同一最新时刻给出不同有效值时标记 `conflict` 并保留候选引用。等值记录可共同提供证据。特征的显式空值只作用于该特征。空查询、读取权限未知和其他字段的更新保留现有值。档案生效依据按字段提供。
- `health.profile(account_id=...)` 从独立档案及其字段证据返回 `{account_id, data_revision, profile, fields}`。`fields` 以属性名为键，提供 `state`、`observed_at` 和可追溯的证据引用。有独立体测实体时提供其 ID，历史可用 `health.query` 查询。档案、测量、资料证据和清理均使用同一套 `Account` Owner 语义。

## 独立睡眠模型

`Sleep` / `sleep` 表达一次有证据定界的睡眠事件。它使用独立统一实体 ID 和 `HealthRecord<Sleep>` 信封，可经 `health.query(entity='sleep')` 查询。`SleepStageInterval` 是关联的时间线记录，`SleepAssessment` 是独立的评估结果，两者以引用关联到事件。用户可分别查看事件、阶段明细和评估，事件的边界、时长及状态均可解释。Apple Health 使用 `Sleep` 作为事件实体，已有 Oura 睡眠投影由后续升级接入。

| 公共字段或关系 | 含义 |
| --- | --- |
| `start`、`end`、`kind`、`window_basis` | 带时区的正时长事件窗口，归一为 UTC 并保留来源偏移。`kind` 只在来源明确标注时表达 `main` 或 `nap`，否则用 `unknown`。`window_basis` 区分来源明确报告的睡眠事件与由在床样本给出的观察窗口。 |
| `in_bed_seconds` | 依据明确的在床区间记录。睡眠事件时间可以包含清醒和无观测的时段。 |
| `observed_asleep_seconds`、`observed_awake_seconds` | 窗口内有证据支持的睡眠和清醒时长。总睡眠 `total_sleep_seconds` 在来源明确报告、或事件窗口被可信阶段完整覆盖时填写。缺失区间通过字段状态和覆盖标记表达。 |
| `stage_durations`、阶段及评估引用 | 可分别记录已观测 `core`、`deep`、`rem` 和未细分睡眠的秒数及字段状态。链接独立 `SleepStageInterval` 和 `SleepAssessment`，保留各自身份与来源。阶段有绝对时间，事件能确定时可提供相对偏移。评估、评分和时长可分别更新及撤回。 |

- HealthKit 允许 `inBed` 和细分阶段重叠。Apple Watch 也可能只在两段睡眠之间给出清醒样本。首期每个正时长 `inBed` 样本可用自身 UUID 建立一个 `Sleep` 事件。阶段有明确的原生关联时沿用它。对于没有明确关联的阶段，仅当它与在床窗口同属一个 Owner、连接和可辨别的原生来源，且完整落在唯一窗口内时才建立关系。来源或窗口不明确的阶段仍可独立查询。 [Apple 睡眠类别和阶段](https://developer.apple.com/documentation/healthkit/hkcategoryvaluesleepanalysis) · [样本、来源和设备](https://developer.apple.com/documentation/healthkit/about-the-healthkit-framework)
- 睡着阶段按区间并集计算，包含未细分的 `asleep`。在床时间另算。阶段重叠时保留可追溯证据，互相矛盾的时段标为冲突，无法判定的时段保持未知。在完整或有来源报告的情况下可表达真实的零时长。计算使用实际时间，可跨午夜和时区偏移变更。
- 事件以来源窗口的稳定键定位。阶段后到、修订或撤回时，只重新计算同一 Owner 和来源下受影响的事件。来源窗口撤回后撤回事件，仍有效的阶段继续独立可查。记录窗口、阶段和计算规则版本的证据，验证反向到来源的追溯。结合完整输入、重放和已处理核心回执，稳定复用事件 ID。规则按受影响窗口和有界关联查询运行，失败时保留原有结果及可恢复待办。

例如同一来源给出 23:00–07:00 的在床窗口、23:30–03:30 和 03:45–06:15 的睡眠阶段，以及 03:30–03:45 的清醒阶段。`Sleep` 记录 8 小时在床、6 小时 30 分钟已观测睡眠、15 分钟已观测清醒。其余 1 小时 15 分钟缺少阶段，`total_sleep_seconds` 保持未报告。补齐阶段后更新同一个事件。

## Apple Health 与统一实体的映射

下表中时间和来源引用用现有 `HealthRecord<T>` 信封。新实体验证主要值、时间形态、方法和单位。显式时间窗统计和累计量各自保留语义；明细和所属总量避免重复计入。

| HealthKit 对象 | 统一实体与选择理由 |
| --- | --- |
| `heartRate`，`restingHeartRate`，`walkingHeartRateAverage` | 复用 `HeartRate` 与 `HeartRateEstimate`。心率的独立点、合并同值区间和明确时间窗统计沿用现有形态，分辨静息与步行估计。明确的逐项心率优先使用明细，结果不叠加同一组顶层汇总。运动状态只保留原有采样上下文。 [Resting heart rate](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/restingheartrate) · [Condensed workouts](https://developer.apple.com/documentation/healthkit/accessing-condensed-workout-samples) |
| `heartRateVariabilitySDNN` | 新增 `HeartRateVariability` / `heart_rate_variability`，字段 `value_ms`、`method`，方法显式写 `sdnn`，公共方法枚举可给 `rmssd` 独立值。方法标识成为查询结果的契约，不用来源名称推断。 [HealthKit SDNN](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/heartratevariabilitysdnn) |
| `oxygenSaturation`，`respiratoryRate`，`bodyTemperature` | 新增 `OxygenSaturation`（`ratio`）、`RespiratoryRate`（`breaths_per_minute`）、`BodyTemperature`（`celsius` 与可选测量部位）。明示单次与明确报告的统计形态。手腕温度、温度偏差通过渠道保留各自上下文。 [HealthKit data types](https://developer.apple.com/documentation/healthkit/data-types) · [Percent unit](https://developer.apple.com/documentation/healthkit/hkunit/percent%28%29) |
| `bloodPressure` 相关样本 | 新增 `BloodPressure` / `blood_pressure`，以原生相关对象的 UUID 定位成对读数，字段 `systolic_mmhg` 与 `diastolic_mmhg`。分别引用同一相关对象中明确配对的成员及转换血缘；成员独立上传时不会再产生一组。成员缺失或仅有未配对读数时保留渠道证据。 [HealthKit blood pressure](https://developer.apple.com/documentation/healthkit/hkcorrelationtypeidentifier/bloodpressure) |
| `stepCount` | 新增 `StepCount` / `step_count`，字段 `count`，保留有限非负的来源数值、样本区间与累计语义，允许零及源返回的小数。iPhone 与手表的重叠样本保留各自来源，单个样本或所有样本的直接相加均无法代表健康 App 日步数。 [HealthKit step count](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/stepcount) |
| `activeEnergyBurned`，`basalEnergyBurned`，`distanceWalkingRunning` | 新增 `EnergyExpenditure` / `energy_expenditure`，显式区分 `active` 和 `basal`、以 `kcal` 记录区间量。新增 `ActivityDistance` / `activity_distance`，组合步行与跑步用 `walking_or_running`，以米记录。能量、距离样本有各自统计窗口和来源，训练统计继续属于训练。 [HealthKit data types](https://developer.apple.com/documentation/healthkit/data-types) |
| `sleepAnalysis`，`mindfulSession` | 睡眠按上文模型生成独立 `Sleep` 事件及 `SleepStageInterval`。`offset_seconds` 扩展为可空，仅在存在可确定的父参考区间时使用。正念仍使用 `MindfulnessSession`。 |
| `HKWorkout` | 复用 `WorkoutSession`，扩展可空 `active_duration_seconds`，使用已报告的活动时长。能量、距离需有明确训练统计或训练汇总。运动活动与事件原样写入渠道，可对确有时间窗口和来源的训练心率统计使用既有 `HeartRate` 并关联训练。 [HKWorkout](https://developer.apple.com/documentation/healthkit/hkworkout) · [Workout events](https://developer.apple.com/documentation/healthkit/hkworkout/workoutevents) |
| `HKActivitySummary` | 新增 `ActivityRingSummary` / `activity_ring_summary`。来源报告日、日边界与时区分别保留。`move_mode` 明确是能量还是活动时间。实际与目标分别用 `move_energy_kcal` / `move_energy_goal_kcal` 或 `move_duration_seconds` / `move_duration_goal_seconds`、`exercise_duration_seconds` / `exercise_duration_goal_seconds`、`stand_hours` / `stand_goal_hours` 表达。Stand 表示达标小时数，连续站立时长另有其原生语义。 [HKActivitySummary](https://developer.apple.com/documentation/healthkit/hkactivitysummary) · [Report day](https://developer.apple.com/documentation/healthkit/hkactivitysummary/datecomponents%28for%3A%29) |
| 出生日期、生理性别、血型、身高、体重、BMI、体脂、去脂体重和腰围 | 记录相应的字段证据，逐项更新账户 `HealthProfile`，按上文规则保留独立时间和来源。 |

首批 Apple Health 映射的体测、体征和活动使用表中类型。应用可按公开实体和字段读取，原生来源标识用于解释而非判断数据含义。已有通用 `Observation`、`NamedQuantity`、`CategoryEvent` 和 `SignalSeries` 继续表达各自适用的现有数据。Apple Health 现场验证缺失、未知、显式 `null` 和有效零的差异。后续扩展先核对真实测量的粒度、时间和可比性，再定义公开模型。

## 后续领域模型

本轮接收服务保存下面的完整原生树及关系。每组统一实体的开发可作为单独任务启动，待具体消费场景确定后冻结契约和验收范围。

| 领域 | 候选模型与验收重点 |
| --- | --- |
| 运动路线 | `WorkoutRoute` 引用训练，路线点有真实时间、坐标及精度。验收覆盖顺序、空路线和私有地理字段的读取权限。 |
| 心电、心搏及听力 | 心电波形按导联、取样时基和电压表达，心搏间期有缺口标志，听力按频率、耳侧和测试条件表达。分别定义时间或频率轴、质量、范围和分块读取。 |
| 临床、文档及处方附件 | 文档版本、FHIR 资源类型和临床有效时间按领域定义。附件有独立身份、父引用和下载生命周期。验证临床时间与设备下载时间彼此独立。 |
| 营养关联、药物及专业类别 | 分别定义组合成员、摄入量及单位、剂量与事件关系、专业分类的编码体系。验证聚合对象与成员共存时的重复计入和来源解释。 |

## 实现与验收范围

- 允许修改 `core/language/`、必要的 `core/engine/` 存储、整合和查询、`core/toolchain/` 和公共命令路由、合成测试与受影响的设计和词汇表。先以独立的合成投影验证存储、查询、解释及字段血缘。具体 HealthKit 字段解析和真实 HTTP 请求由后续服务单元验证。
- 验收覆盖实体注册、载荷编码解码、有限值和单位边界、按字段更新和并发提交、旧样本迟到、撤回回退、同一时间冲突及 Owner 隔离。睡眠用例覆盖跨午夜、在床与入睡重叠、阶段间隙、不可归属阶段、多来源并存、晚到或撤回后事件 ID 稳定，以及完整撤回和离线恢复。新增物化档案、睡眠及关系同步纳入连接清理与统一数据重建验证。记录统一模型和规则版本，更新公开设计里的独立实体、档案字段与睡眠语义。
- 构造两个账户下拥有相同上游 ID、时间、测量值或睡眠来源标记的记录，确认档案选值、阶段关联、统计和撤回分别归属原账户。覆盖缺失 Owner、关联跨 Owner 和调用者与 Owner 不同的情况。拒绝的输入不得改变其他账户记录，合法家庭协作由目标账户持有结果。
