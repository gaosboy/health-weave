# 单元 oura-heart-rate-integration 规格（v1，已确认）

## 基线与边界

- 基线 `main` 的 `5fb001f5c01ceb3af172adb0490f516a42e8b044`，工作区及暂存区干净。依据 [需求 v1](request.md) 和 [计划 v1](plan.md) 执行。
- 修改范围为 Oura 整合器与其映射说明、Language 中旧心率指标的注册、直接消费或生成这些旧心率载体的合成演示及应用代码、相应测试和设计资料。沿用 `HeartRate` 与 `HeartRateEstimate` 已验收的字段和时间契约。
- 从设计、双语开发指引、词汇表和引入该约束的设计与计划中删除统一事实只能依赖一个渠道记录，以及禁止渠道记录合并的规约。实现说明可描述触发整合的当前记录、稳定子键和字段血缘。Owner 隔离、证据可追溯、重放及事务边界继续作为约束。本轮无需通用跨渠道匹配和存储改造。

## Oura 规则

| 来源 | 统一实体与字段 |
| --- | --- |
| `/heartrate` | `timestamp` 对应 `HeartRate(kind='point', bpm=...)`，保留 `source` 场景及路径血缘。所有来源枚举按点表达，包含 `rest`。 |
| `sleep.heart_rate`、`session.heart_rate` | 按 `timestamp + index × interval` 产生每个有效值的 `HeartRate` 点，使用原数组索引建立稳定子键。`interval` 表示采样间距。来源路径和父事件引用随投影血缘保留。空位置保留在渠道证据中，时间轴继续计入该位置。 |
| `sleep.average_heart_rate`、`sleep.lowest_heart_rate` | 同一个睡眠事件的已知统计写入一条 `HeartRate(kind='window_summary')` 的 `mean_bpm`、`minimum_bpm`。以睡眠起止定位，按字段保留存在性和血缘。 |
| `sleep` 主睡眠 | 对 `type='long_sleep'` 且提供 `lowest_heart_rate` 的事件，额外生成 `HeartRateEstimate(behavior='resting')`。这是按主睡眠最低心率生成的 Oura 渠道估计，关联该睡眠及其心率统计，记录输入路径与规则。缺少该值时保留已有采样与统计结果。 |
| Readiness 的 `contributors.resting_heart_rate` 及嵌套同名字段 | 保持原生 `Score` 贡献项的语义和字段状态。 |

Oura 快照给出睡眠均值和最低值的 bpm 语义，并说明 API 和 App 的输入粒度差异。Oura 产品资料将夜间最低心率用于静息心率语义。据此将主睡眠最低值作为本地静息估计输入，来源及推导记录在血缘中。新规则按平台提供的时间或事件信息定位，不推测 App 数值或附带未知行为。 [Oura OpenAPI 1.43](../../oura-api/openapi.json) · [Oura 静息心率说明](https://support.ouraring.com/hc/en-us/articles/360025588793-Resting-Heart-Rate)

版本变更需覆盖渠道规则、来源血缘及输出身份。数组原始索引、正采样间隔、跨时区时间、有效零值、空位置、任意单项睡眠统计、睡眠撤回和重放均有验收用例。按已有限制预检逐点投影数量，预算失败继续保留已提交的渠道修订与待整合状态。

## 旧心率载体退出

- 两种 Observation 实现都移除心率指标注册。`SignalSeries` 退出心率，但继续表达 HRV、运动计数和分类信号。使用合成的步数数据维持独立 Observation 演示、分析与报告的端到端覆盖。
- 心率展示走新实体的 bpm 字段及统计或行为语义。对旧读写没有转换层。平台字段名、OpenAPI 快照与渠道原始样本保留供追溯。历史评估报告保留为已提交候选的历史证据。
- 新规则通过现有 `health.query`、`health.explain` 和关联查询验证。验收涵盖真实入口上的合成 Oura 写入和离线重整合、工作记录更新和撤回、账户范围、演示和仪表板读取新负载的回归。

## 本地清理范围

已确认的目标为默认运行目录 `~/.health-weave/record/`，使用现有 `--unified-data` 范围。预览有 13,601 条统一记录、12,219 条核心渠道记录头、12,219 条整合回执及 1 条旧同步任务。12,219 条 Oura 渠道修订保留并重置整合确认。该目标跨此运行目录全部账户，保留账户与连接、授权和密钥、归档及既有输出。仓库 `.runtime/demo` 是另一个旧版演示环境，验证时另建临时目录。

应用前复核路径和预览，使用现有锁和安全检查。应用后验证核心健康记录和回执计数为零、Oura 渠道修订数与应用前一致、确认位已重置。清理属于一次本地操作，测试不使用真实记录或发起真实同步。
