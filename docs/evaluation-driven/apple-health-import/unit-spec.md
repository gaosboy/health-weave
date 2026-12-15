# Apple Health 渠道导入规格（v1，待确认）

## 基线与目标

从 `main` 的 `439c503d2628a66fe6a49befc8e7f9dd8fdefb90` 开始，初始工作区和暂存区干净。依据[需求 v1](request.md)和[计划 v1](plan.md)实现 `apple_health` 推送渠道。记录 API、渠道数据模型、整合器的独立版本。本文的 Apple 官方资料于 2026-12-15 查阅，后续 API 与映射参考沿用对应证据。

## HealthKit 对象及其采集语义

| 对象族 | 请求记录树及采集约定 | Apple 资料 |
| --- | --- | --- |
| 样本通用字段 | 每个 `HKSample` 带原生类型标识、UUID、带偏移的起止时间、可选 `hasUndeterminedDuration`、`metadata`、`source_revision`（`source.bundle_identifier` 与名称、版本、产品型号、操作系统版本）和 `device`。起止一致表达点。来源 App、产生数据的设备和上传 App 是三个独立对象。 | [HKSample](https://developer.apple.com/documentation/healthkit/hksample) · [HealthKit framework](https://developer.apple.com/documentation/healthkit/about-the-healthkit-framework) · [HKSourceRevision](https://developer.apple.com/documentation/healthkit/hksourcerevision) · [HKDevice](https://developer.apple.com/documentation/healthkit/hkdevice) |
| `quantity` | `data.quantity` 记录 `value` 和 HealthKit `unit`，同时保留 `aggregation_style`、`count`、可访问的统计及 `series` 的逐项时间和值。大于一项的样本由独立序列查询展开，顶层的总量或均值与各项分开保存。步数是区间累计量，多设备采集各自保留。HealthKit 的百分比单位值域为 0 到 1。 | [Quantity samples](https://developer.apple.com/documentation/healthkit/hkquantitysample) · [Quantity series query](https://developer.apple.com/documentation/healthkit/hkquantityseriessamplequery) · [Condensed workout samples](https://developer.apple.com/documentation/healthkit/accessing-condensed-workout-samples) · [Step count](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/stepcount) · [Percent unit](https://developer.apple.com/documentation/healthkit/hkunit/percent%28%29) |
| `category` | `data.value` 保存原生整数枚举，允许未知值。每条睡眠类别独立保留，睡眠阶段可与在床区间重叠，区间边缘可能缺少细粒度样本。 | [Category samples](https://developer.apple.com/documentation/healthkit/hkcategorysample) · [Sleep analysis](https://developer.apple.com/documentation/healthkit/hkcategoryvaluesleepanalysis) |
| `correlation` | `data.members` 保存成员类型标识和 UUID，可附完整子样本对象。血压的收缩压和舒张压、食物的营养样本保留各自原生单位。单独采集的成员继续用其自身身份。 | [HKCorrelation](https://developer.apple.com/documentation/healthkit/hkcorrelation) · [HealthKit samples](https://developer.apple.com/documentation/healthkit/samples) |
| `workout` | `data` 保留原生活动类型整数、活动时长、事件、活动分段、按类型分组的统计与关联样本 UUID。活动时长可因暂停而短于起止时差。训练路线作为独立样本引用训练 UUID。 | [HKWorkout](https://developer.apple.com/documentation/healthkit/hkworkout) · [Workout events](https://developer.apple.com/documentation/healthkit/hkworkout/workoutevents) |
| `workout_route`、`heartbeat_series`、`electrocardiogram`、`audiogram` | `data` 可保存查询得到的成批位置、相对时间和缺口标志、心电电压与导联、听力频率与耳侧。保存采样时钟、单位、原生统计与未知字段。路线位置、心搏序列、心电电压等按各自查询顺序序列化。 | [Reading route data](https://developer.apple.com/documentation/healthkit/reading-route-data) · [HealthKit series data](https://developer.apple.com/documentation/healthkit/reading-and-writing-healthkit-series-data) · [ECG](https://developer.apple.com/documentation/healthkit/hkelectrocardiogram) · [Audiogram](https://developer.apple.com/documentation/healthkit/hkaudiogramsample) |
| `clinical`、`attachment` | `data` 保存临床显示名、FHIR 资源的版本、类型、标识、来源以及可用时的原始内容。临床样本的起止时间表示下载时间，留在渠道层。附件以附件 UUID 为身份，引用父样本，保存内容类型、大小、元数据及原始字节。二进制值使用带编码说明的 Base64 结构。 | [Clinical records](https://developer.apple.com/documentation/healthkit/accessing-health-records) · [HKClinicalRecord](https://developer.apple.com/documentation/healthkit/hkclinicalrecord) · [HKAttachment](https://developer.apple.com/documentation/healthkit/hkattachment) |
| `activity_summary`、`characteristic` | 活动环用选定公历、报告日、时区和时间边界表达，保存 Move 模式、活动能量或移动时间、锻炼时间、站立小时与各自目标。特征按原生类型标识保存快照，日期组件与枚举按原生含义记录。 | [HKActivitySummary](https://developer.apple.com/documentation/healthkit/hkactivitysummary) · [Summary date components](https://developer.apple.com/documentation/healthkit/hkactivitysummary/datecomponents%28for%3A%29) · [HealthKit data types](https://developer.apple.com/documentation/healthkit/data-types) |
| 其他样本 | 文档、可验证临床记录、状态与情绪、计分评估、药物事件、视力处方及未来样本可使用 `sample` 及原生类型标识。`data` 记录 SDK 类和完整客户端序列化内容。渠道存储对未知类型和扩展字段开放。 | [HKSample subclasses](https://developer.apple.com/documentation/healthkit/hksample) · [HealthKit queries](https://developer.apple.com/documentation/healthkit/queries) |

iOS 客户端按受支持、获授权且实际可读取的类型穷尽历史。App 可以识别有限历史授权的最早可读日期，读取结果为空也可能对应拒绝访问。终页只证明客户端完成此次可见数据枚举。增量由 App 按类型与过滤条件持久化 `HKQueryAnchor`。App 在服务器确认收集后保存该页确认的进度，在整个变化流完成后推进正式锚点。`HKDeletedObject` 提供 UUID 和可用元数据，删除证据可能被系统清理。以 HealthKit 显式删除为准，空页和历史扫描均不触发撤回。 [HealthKit authorization](https://developer.apple.com/documentation/healthkit/authorizing-access-to-health-data) · [Anchored queries](https://developer.apple.com/documentation/healthkit/hkanchoredobjectquery) · [Deleted objects](https://developer.apple.com/documentation/healthkit/hkdeletedobject)

## 接收协议和隔离

- 可信本地 CLI 启动 `apple-health serve`，通过 `Account` 体系选择数据所有者和一个稳定的本地客户端连接，保留操作者身份。缺省只监听回环。实际局域网连接显式指定监听地址和客户端信任的证书及私钥。接收器使用 HTTPS、绑定单个连接的高熵短期 Bearer 凭证、有限请求时长和大小，拒绝跨源浏览器调用及歧义 HTTP 消息。凭证由本地操作者经私有文件交付，停服失效。请求禁止改变账户、连接或操作者，响应只暴露上传所需的状态与计数。 [App Transport Security](https://developer.apple.com/documentation/security/preventing-insecure-network-connections) · [iOS local network usage](https://developer.apple.com/documentation/bundleresources/information-property-list/nslocalnetworkusagedescription)
- `GET /v1/apple-health/capabilities` 返回 API 版本、记录族、当前整合类型及硬限制。`PUT /v1/apple-health/streams/{stream_id}/pages/{ordinal}` 提交一页。`GET /v1/apple-health/streams/{stream_id}` 查询已接受的下一页序号、是否终结及收集和整合状态。`POST /v1/apple-health/streams/{stream_id}/abandon` 关闭中断流并保留已接受证据，允许新流继续。
- 一条流对应一个 UUID、一个记录族和原生类型标识、一个固定选择范围。页 JSON 以 `schema_version`、`resource.kind`、`resource.type_identifier`、`selection`、`terminal` 和 `records` 或 `record_part` 表达。`selection` 支持样本起点的时间区间、日汇总的报告日区间、特征快照及锚点变化。历史窗口使用半开区间 `[start, end)`，按源声明的选择时区分别记录范围，保留记录结束时间跨越区间的情况。快照与锚点变化保留完成状态。范围和类型在同一流上固定。
- 页序号从零开始，客户端每次发送一页并等待回执。每个连接同时只允许一个未终结的流，新流可用新的 UUID 重扫。缺页、资源或选择范围变化、终页后的不同上传以及同页号不同字节均返回冲突。重复发送相同字节返回既有页收集结果和当前整合状态。结构性错误可在同一页序号用纠正后的内容重试。空终页可结束流。覆盖只随完整终页链发布，空终页保留权限可见性语义。
- 对象包含 `operation`（`upsert` 或 `delete`）、身份、通用字段和 `data`。完整页最多 500 条，请求体最多 8 MiB。大对象按一个记录的 UTF-8 JSON 原始字节串分片，`record_part` 携带连续分片序号、总片数、内容摘要及 Base64 数据。同一流最多暂存一个未完成记录，最多 64 MiB、32 片。最后一片验证字节、摘要及记录结构后一次性提交完整记录，未完成的对象不可整合，流也不能以缺片状态完成。
- 严格校验 UTF-8 JSON、重复对象键、日期、必需身份、结构边界和非有限数；保留嵌套值、原生枚举、显式 `null`、缺失字段和零。元数据里的非 JSON 原生值使用带类型标记的对象，例如日期、单位量或 Base64 字节；未知结构保留。相同自然键且不同记录体的同页冲突使整页失败，合规的未知类型作为渠道记录提交。

合成步数页示例。`read_visibility` 可报告系统给出的最早可访问时间；在没有该信息时使用 `unknown`。

```json
{
  "schema_version": 1,
  "resource": {
    "kind": "quantity",
    "type_identifier": "HKQuantityTypeIdentifierStepCount"
  },
  "selection": {
    "kind": "time",
    "start": "2026-12-01T00:00:00+08:00",
    "end": "2026-12-02T00:00:00+08:00",
    "timezone": "Asia/Shanghai",
    "read_visibility": "unknown"
  },
  "terminal": true,
  "records": [
    {
      "operation": "upsert",
      "uuid": "24cbb485-f37e-4efa-b275-970db61133fe",
      "start_date": "2026-12-01T07:45:00+08:00",
      "end_date": "2026-12-01T07:50:00+08:00",
      "source_revision": {"source": {"bundle_identifier": "example.synthetic"}},
      "device": null,
      "data": {"quantity": {"value": 120, "unit": "count"}, "aggregation_style": "cumulative", "count": 1}
    }
  ]
}
```

## 持久化与整合

- 归档通过受信上传路径取得的、在请求限制内的原始字节及获取上下文，再解码内容。渠道索引按所有者、连接、原生资源、记录身份及采集序列组织。样本和附件使用规范化 UUID，活动摘要使用公历报告日和时区，特征使用原生标识。不同连接的 UUID 分开，保证源 App 与设备稳定地留在证据中。对同一身份提交有变化的完整对象可产生新修订。同一 UUID 的旧采集或删除前数据无法覆盖较新结果。显式删除提交墓碑并撤回对应统一子记录。
- Apple Health Link 的加密 SQLite 存储分开维护流、页和分片回执、完整修订、当前头、待整合工作、完成窗口。页事务原子提交回执、完整修订和待办。连接租约串行处理上传、恢复和重整合，写锁下重查连接处于活动状态。归档上下文保存采集序列、流与当时的前序位置。恢复据此找回当时可接受的孤立页并重建终页链；拒绝的跳页、与当前回执冲突的内容和已放弃流的未提交页保持隔离。缺密钥时明确失败。渠道与核心延续两个事务，核心提交统一记录和整合回执后才确认渠道待办。连接清理沿用公开 purge 的隔离和停止写入语义。
- 有时间窗口的收集与整合覆盖按账户、连接、原生资源、范围类型和时区单独计算，分离不相邻范围。待整合关联到该页触及的修订，覆盖在整合确认后推进。HTTP 收集回执与整合状态分开返回；整合失败时保留渠道证据和待办，并可经现有 `sync.recover` 与 `integration.reintegrate` 离线处理。`sync.run` 对推送连接返回明确的处理结果，混合场景保留既有拉取渠道能力。`health.query`、`health.explain`、`integration.related` 沿用公开入口。
- `AppleHealthIntegrator` 使用版本化映射、稳定子键和字段级血缘。顶层统计与明细在统一侧选择合适的表达，避免将同一数量同时当作汇总和独立采样计入。通过无统一结果的渠道修订覆盖其他可接收对象。整合错误与预算失败保留渠道修订和待办。

| 来源 | v1 统一整合 |
| --- | --- |
| 心率、静息心率、步行平均心率 | `HeartRate` 点、区间或已提供的窗口统计。可使用序列逐项映射，使用稳定子键和原始路径。静息与步行估计使用 `HeartRateEstimate` 并保留各自行为语义。 |
| 步数、活动／基础能量、步行跑步距离、体重、身高、氧饱和度、呼吸率、体温、HRV SDNN | 映射为已有类型的 `Observation`。数量保留确定的点值、均值或区间累计语义和单位转换。步数保留来源粒度，多个设备的样本可有时间重叠。氧饱和度沿用 `[0, 1]` 比例。 |
| 睡眠、正念类别 | `SleepStageInterval` 保留独立区间与原生枚举，未知值仍可追溯。正念时段映射到 `MindfulnessSession`。 |
| 训练与日活动环 | `WorkoutSession` 保留训练类别及有明确来源的能量和距离。`DailyActivity` 可记录活动环的活动能量、移动或锻炼时间、站立及目标。目标与实际分开，报告日使用客户端日历边界。 |
| 相关对象、复杂序列、特征、临床及其他对象 | 在渠道层保留原生字段、成员和引用。具备独立映射的相关成员按自身 UUID 输入；记录间引用可以通过证据和关联追溯。 |

## 交付与验收范围

- 允许修改 `core/adapters/link/`、Apple Health 整合器及其注册、为接收和发现推送渠道所必需的 `core/language/`、`core/engine/`、`core/toolchain/`、`core/applications/`，以及 `tests/`、`docs/apple-health-api/` 和受影响的文档、索引及 Skill 说明。现有存储若有共用改动须验证兼容已有数据。模拟器脚本放在 `tests/` 并配运行说明，使用标准 HTTPS 请求和合成数据，可在单机用临时证书、密钥替身和运行目录验证。
- 验收应通过 CLI 或脚本调用真实本地 HTTPS 接收端及 ToolChain 公共读取端，核验分批导入、长记录、时间和单位、重试、撤回、显式和空值状态、原始字节归档、完整渠道修订、统一关联和离线重放。异常场景覆盖错误凭证、账户隔离、越序和冲突、畸形或过大请求、部分故障、失去密钥、未确认整合及清理隔离。现有 Oura 与合成流程运行完整回归。
