# 统一健康模型升级规格（v2，待确认）

单元 `unified-health-model`。代码基线为 `ef751f1`，起始工作区干净。按[需求](../request.md)为 Apple Health 扩展统一模型和公开查询。先完成独立的模型与查询验收，再把提交交给[接收服务单元](../apple-health-service/unit-spec.md)。更新 [统一健康模型设计](../../../design/health-model.md)、实体清单、词汇表及相关查询说明。Oura 整合器、旧健康库迁移及对旧投影的兼容工作属于后续任务。

## 健康档案

现有 `HealthProfile` 已包含 `height_m`、`weight_kg`、`birth_date`、`biological_sex`、`reported_age` 和 `effective_date`。它支持渠道返回的资料快照。Apple Health 的身高和体重分别来自有 UUID 和采样时间的数量样本，出生日期和生理性别来自各自的特征查询，更新时机彼此独立。把这些样本作为一个整体写回会使单字段变更覆盖其他字段，也会丢失身份和历史。 [Height](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/height) · [Body mass](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/bodymass) · [Characteristics](https://developer.apple.com/documentation/healthkit/about-the-healthkit-framework)

| 统一类型或查询 | 设计 |
| --- | --- |
| `BodyHeight` / `body_height` | 每个有效身高样本形成一条测量记录，字段 `height_m`，以来源量和单位换算到米。记录外层保存样本时间、Owner、原生 UUID 关联和血缘，沿用稳定键及撤回语义。 |
| `BodyWeight` / `body_weight` | 每个有效体重样本形成一条测量记录，字段 `weight_kg`，保留同样的来源证据。身高与体重的可用于当前档案值要求有限正数及可验证的单位和采样时间。 |
| `HealthProfile` / `health_profile` | 采集独立特征时按特征稳定身份形成稀疏来源档案，保留直接读到的公历出生日期、生理性别，并新增可空的 `blood_type`。已报告年龄继续有其独立含义。缺失、显式空、不可访问及未知枚举通过字段状态与证据表达。 |
| `health.profile(account_id=...)` | Engine 在同一 Owner 的查询快照内返回 `{account_id, data_revision, profile, fields}`。`profile` 使用 `HealthProfile`，`fields` 以属性名为键，提供 `state`、`entity_ids` 和可空的 `observed_at`。第一阶段规则以 Apple Health 带来源的档案记录与独立体测为输入。返回结果为现算视图，直接按 `health.query` 查询测量历史和来源记录。 |

- 当前身高和体重分别取该字段最近一次有效测量，按样本结束时间（点样本为该时刻）排序。新上传的旧测量只增加历史。删除当前来源记录后回退到仍有效的前一值。不同来源同一最新时刻给出不同有效值时，标记 `conflict`，返回候选引用。等值记录可共同提供证据。每字段可有各自时间和来源，不生成一个虚构的全档案时间。
- 特征的显式空值按该特征契约更新字段；空查询、读取权限未知、或另一属性的更新不清除它。出生日期按日期表达，不转成 UTC 时间戳；没有来源报告的年龄时，`reported_age` 保持未报告。历史、当前档案和撤回均使用同一个 `Account` Owner，沿用 ToolChain 的调用者语义。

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
| `sleepAnalysis`，`mindfulSession` | 复用 `SleepStageInterval` 和 `MindfulnessSession`。睡眠以绝对起止时间记录；将 `offset_seconds` 扩展为可空，仅在存在可确定的父参考区间时使用。保留在床与阶段的重叠、未知枚举及不同来源，同一次睡眠可在后续依据明确规则组装为 `SleepEpisode`。 [Sleep analysis](https://developer.apple.com/documentation/healthkit/hkcategoryvaluesleepanalysis) |
| `HKWorkout` | 复用 `WorkoutSession`，扩展可空 `active_duration_seconds`，使用已报告的活动时长。能量、距离需有明确训练统计或训练汇总。运动活动与事件原样写入渠道，可对确有时间窗口和来源的训练心率统计使用既有 `HeartRate` 并关联训练。 [HKWorkout](https://developer.apple.com/documentation/healthkit/hkworkout) · [Workout events](https://developer.apple.com/documentation/healthkit/hkworkout/workoutevents) |
| `HKActivitySummary` | 新增 `ActivityRingSummary` / `activity_ring_summary`。来源报告日、日边界与时区分别保留。`move_mode` 明确是能量还是活动时间。实际与目标分别用 `move_energy_kcal` / `move_energy_goal_kcal` 或 `move_duration_seconds` / `move_duration_goal_seconds`、`exercise_duration_seconds` / `exercise_duration_goal_seconds`、`stand_hours` / `stand_goal_hours` 表达。Stand 表示达标小时数，连续站立时长另有其原生语义。 [HKActivitySummary](https://developer.apple.com/documentation/healthkit/hkactivitysummary) · [Report day](https://developer.apple.com/documentation/healthkit/hkactivitysummary/datecomponents%28for%3A%29) |
| 出生日期、生理性别、血型、身高、体重 | 按上文档案设计处理。体脂、BMI 等额外体组成数据先在渠道层保留，消费需求明确后再扩展档案。 |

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

- 允许修改 `core/language/health/`、必要的 `core/engine/` 查询、`core/toolchain/` 和公共命令路由、合成测试与受影响的设计和词汇表。先以独立的合成投影验证存储、查询、解释及字段血缘。具体 HealthKit 字段解析和真实 HTTP 请求由后续服务单元验证。
- 验收覆盖实体注册、载荷编码解码、有限值和单位边界、采样与汇总时间约束、同时并存的两种档案测量、旧样本迟到、最新值撤回回退、同一时间冲突及 Owner 隔离。记录统一模型与字段版本，更新公开设计里的实体清单及 Profile 读取语义。
