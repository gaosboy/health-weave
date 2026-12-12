# 单元 heart-rate-model 规格（v3，已确认）

## 基线与范围

- 基线为 `main` 的 `48ba38ac262055dce00e756b1308669388560519`。开始时工作区与暂存区干净。
- 实现 [需求 v3](request.md) 与 [计划 v3](plan.md)。主要修改范围是 `core/language/health/`、相关合成用例、`docs/design/health-model.md` 和 `docs/design/runtime.md`。
- `HeartRate`（`heart_rate`）和 `HeartRateEstimate`（`heart_rate_estimate`）各自定义初始契约，使用现有统一记录信封和存储结构。现有渠道映射、其他健康实体、既有记录和运行数据处理方式沿用当前实现。本单元的运行验证只使用临时数据。

## HeartRate 时间维度

| `kind` | 数值字段，单位均为 bpm | 统一记录时间 |
| --- | --- | --- |
| `point` 点采样 | 必填 `bpm`，统计字段为空 | 带时区的 `start`，`end` 为空。来源的同起止点归一为这一形式。 |
| `interval_value` 区间单值 | 必填 `bpm`，统计字段为空 | 带时区的 `start` 和 `end`，且 `start < end`。用于来源将一个样本关联到区间，或该样本只能定位到区间的情况。 |
| `window_summary` 窗口统计 | `minimum_bpm`、`maximum_bpm`、`mean_bpm`、`median_bpm`、`representative_bpm` 至少有一个值，`bpm` 为空 | 带时区的 `start` 和 `end`，且 `start < end`。来源明确窗口仍进行中时，`window_open=True`，保留 `start`，`end` 为空。 |

- 区间单值沿用来源的样本时间范围。窗口统计表达对窗口内数据计算后的结果。有明确均值语义的两分钟汇总使用 `mean_bpm`，只知道区间位置的单一采样使用 `interval_value`。
- 统计按来源明确说明的结果映射到最低、最高、平均或中位。采样粒度、权重、过滤、覆盖率和渠道算法保留在来源数据或血缘中。例如，Oura 睡眠均值和 HealthKit 查询均值都使用 `mean_bpm`，各自保留来源记录。
- `representative_bpm` 表示来源报告的窗口代表值，其数学统计语义未明确或无法归入四个标准字段。这个字段可与含义明确的其他字段一同提供。每条记录至多保存一个代表值；同一窗口有多个无法归类的独立结果时，以来源身份和稳定子键分别保留。代表值不参与最低、最高、平均及中位之间的数值关系验证。
- `window_open` 默认 `False`，仅窗口统计可设置为 `True`。开放窗口只接收来源已给出的统计值。记录事件时间和覆盖边界由来源证据确定，`created_at`、`updated_at` 和采集时间保留各自原本的语义。所有时间比较使用带时区的实际时刻。
- 同一条窗口记录里的标准字段代表同一组统计结果。已提供的最低值和最高值要有序，已提供的平均值和中位值须满足各自可用的上下界。来源只提供部分统计量时，缺失统计量保留空值，缺失状态沿用 `field_states`。

## HeartRateEstimate 行为维度

- 必填 `behavior` 和 `bpm`。首批行为为 `resting`（静息）和 `walking`（步行）。`bpm` 表示结合心率和指定行为得出的结果。采样时的静止或步行状态属于采样证据，只有来源明确提供行为估计，或系统确实执行了行为估计时，才产生这一实体。
- 使用已知的观察时间或窗口、来源的 `reporting_date`，或 `relations` 中的相关行为事件定位，至少提供一项。若提供 `end`，需有 `start` 且 `start < end`。可选 `lookback_days` 为来源明确给出的正整数结果跨度，例如七日滚动静息心率；它不作为精确起止时间的依据。
- `relations` 可关联参与估计的 `HeartRate` 与睡眠、运动等行为事件。平台直接报告估计时，可以只有行为、结果及定位信息，输入样本按来源实际提供的证据保留。本轮实现模型契约，估计计算由后续消费或渠道逻辑负责。

两个实体的 bpm 字段只接受有限的非负数值，允许零及小数，拒绝布尔值和字符串。关系与来源证据沿用现有统一模型语义。

## 平台调查与覆盖判断

| 平台 | 官方接口与产品口径 | v3 结果映射 |
| --- | --- | --- |
| Oura | V2 `/heartrate` 提供 `timestamp`、`bpm`、`source`。睡眠和冥想可带间隔及样本数组。官方快照说明 API 的睡眠平均和最低心率基于 30 秒样本，App 对应值基于聚合后的 5 分钟样本。 [官方 V2](https://cloud.ouraring.com/v2/docs) · [官方快照](../../oura-api/openapi.json) | `/heartrate` 进入点采样，睡眠最低及均值进入 `minimum_bpm` 和 `mean_bpm`。采样背景和粒度随来源证据保留。`source=rest` 仍是普通采样，Readiness 的同名贡献项保留评分语义。 [仓库映射清单](../../oura-api/mapping.md) |
| WHOOP | V2 训练和生理周期提供均值、最大值。当前周期可只有开始时间，数值随评分状态提供。Recovery 报告静息心率，并提供睡眠和周期关联。云 API 无连续心率，设备可通过 BLE 广播。 [训练](https://developer.whoop.com/docs/developing/user-data/workout/) · [周期](https://developer.whoop.com/docs/developing/user-data/cycle/) · [恢复](https://developer.whoop.com/docs/developing/user-data/recovery/) · [连续心率说明](https://developer.whoop.com/docs/developing/support/) | 训练和周期统计进入 `mean_bpm`、`maximum_bpm`，明确仍在进行中的周期可按开放窗口保存已报告统计。Recovery 进入与睡眠或周期关联的 `resting` 估计。 |
| Apple Health | HealthKit 的 `heartRate` 有点和区间样本，可把同值的训练样本合成一条区间记录。统计查询支持平均、最小和最大。HealthKit 另提供静息心率和步行平均心率。 [压缩训练样本](https://developer.apple.com/documentation/healthkit/accessing-condensed-workout-samples) · [算术聚合](https://developer.apple.com/documentation/healthkit/hkquantityaggregationstyle/discretearithmetic) · [静息心率](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/restingheartrate) · [步行心率](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/walkingheartrateaverage) | 合并的单值采样进入 `interval_value`。统计查询结果进入标准字段。静息及步行平均进入对应的行为估计实体。 |
| Garmin | Connect 的全天图使用两分钟平均值，活动图使用秒级数据，全天最高与活动最大基于不同粒度。日静息心率取 24 小时内最低的 30 分钟均值，部分设备另提供七日滚动静息均值。FIT 可带时间戳和活动心率。 [显示口径](https://support.garmin.com/en-US/?faq=dLag82HPPk0l4T2tRELSgA) · [静息算法](https://support.garmin.com/en-US/?faq=F8YKCB4CJd5PG0DR9ICV3A) · [Health API](https://developer.garmin.com/gc-developer-program/enterprise/health-api/) · [Personal API](https://developer.garmin.com/gc-developer-program/personal/swagger-docs/) · [FIT 协议](https://developer.garmin.com/fit/protocol/) | 有边界证据的两分钟均值进入 `mean_bpm`。全天最高和活动最大都使用 `maximum_bpm`，随各自的时间范围和来源记录保存。日静息和七日滚动均值都进入 `resting` 估计，七日结果携带 `lookback_days=7`。具体 API 字段和时间锚点仍需按接口证据确认。 |

心率分区时长、资料中的个人最大心率估计、心率恢复差值、HRV、逐搏间隔和告警各有独立语义。本轮模型集中表达有时间含义的 bpm 采样、窗口统计及静息或步行估计。密集序列的分块和样本缺失仍由现有 `SignalSeries` 表达。

## 验收结果

- 注册表分别解析 `heart_rate` 和 `heart_rate_estimate` 为两种独立的强类型负载。两种实体可独立构造并从 JSON 往返。构造和解码拒绝不合法的数值、字段组合及未知负载字段。
- `Projection` 按实体验证时间或行为事件关联。点采样以一个时间点定位。区间单值和闭合窗口需要正时长，开放窗口须有开始而无结束。估计至少有一项有效的时间或行为事件关联。
- 合成用例区分 Apple 的区间单值与窗口均值、WHOOP 开放及闭合周期统计、Garmin 日静息与七日静息估计。有相同结果语义的跨渠道统计进入同一个标准字段。仅提供 `representative_bpm` 的窗口记录也可完整往返。
- 合成投影通过现有持久化产生两个实体的查询结果。`health.query` 支持各自的选择器，`all` 返回两者，并沿用查询账户范围。
- 真实账户、运行目录和渠道数据不参与验证。合成 demo 使用新建的独立临时运行目录。
