# 运行能力与公共操作

本文记录共享运行能力。设计契约见[架构](architecture.md)和[健康模型](health-model.md)，具体渠道的操作、授权方式和支持范围见[渠道研发案例](../agent-guides/oura-integration-case-zh.md)所链接的渠道资料。

## 运行路径

渠道同步通过 ToolChain 进入 Engine。Link 串行获取并归档每页，原子提交完整渠道修订、页回执和待整合记录。Engine 调用注册的渠道整合器，按稳定来源记录和子键原子保存统一记录、关联与回执，再确认渠道待办。整合逐条处理已提交修订。同步前处理遗留待办，每页入库后继续整合。

独立合成流程覆盖范围采集、原始证据、Observation 查询、分析和本地 HTML 报告。安装后可用测试运行目录验证：

```sh
health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

## 公共操作

模型 v3 支持[独立档案、睡眠和体测](health-model.md#账户档案与证据)。使用 `health-weave --actor <caller> profile --account <owner>` 读取档案，或以 `query --entity sleep`、`query --entity body_weight` 等分别读取历史。省略 Owner 时使用调用者。[Apple Health 接收服务](../apple-health-api/README.md)通过本地 HTTP 接收配对客户端的分页上传。拉取同步单独列出 push_only 连接，离线恢复处理待整合修订。旧渠道的 health_profile 和 sleep_episode 仍由原映射提供。

`health.query` 可按 `heart_rate`（采样与窗口统计）和 `heart_rate_estimate`（静息与步行估计）分别读取已写入的 bpm 记录，`all` 包含两类记录，均沿用目标账户范围。详见[心率模型](health-model.md#心率采样统计与行为估计)。Oura 整合器 v2 将直接心率及睡眠、正念数组映射为点，将睡眠平均值与最低值写入同一窗口统计。主睡眠最低值另生成静息估计。Observation 与 SignalSeries 不再承载 bpm，旧记录无转换层。合成演示分析三条步数观测。

| 操作 | 行为 |
| --- | --- |
| `sync.run` | 选择账户、连接或来源以及资源与窗口。支持指定范围、从显式历史起点同步至指定或最新边界，以及按资源采集进度回看后增量同步。 |
| `sync.recover` | 从已归档证据补登记渠道页，核验已完成的分页链并处理待办。已有核心回执时可补做渠道确认。 |
| `health.profile` | 读取目标账户当前档案与各字段的状态、有效时刻、证据和数据修订。 |
| `health.query`、`devices.query`、`health.explain` | 查询类型化统一记录、设备和来源证据。统一查询分页最多 1,000 条，每页有 4 MiB 数据预算。数据修订变化后拒绝旧游标。 |
| `integration.related` | 按渠道记录 ID 或统一记录 ID 查询关联。返回来源引用、修订及规则版本和统一子记录标识，支持分页及纳入已撤回记录。 |
| `integration.reintegrate` | 按账户、连接和资源离线读取已提交的当前版本。新版本规则覆盖存量记录，同修订同整合器版本按回执跳过。 |
| `data.purge_connection` | 清理指定连接的健康数据、关联、待办、归档及相应本地产物。授权保留。 |
| `sources()` | 查询已注册来源的能力声明、资源及版本。 |

公开 `Operations` 绑定调用者，显式 `account_id` 可以选择数据所属账户。`self` 始终指调用者。通用 JSON 分发使用公共操作白名单，授权界面走受信任的本地操作。API 和 Skill 适配进程内调用，远程认证不在当前能力范围内。来源授权由 Link 在声明支持时提供。

## 进度、窗口及失败

- 渠道同步和统一查询的公共日期范围使用 `[start, end)`，同步 CLI 的日期结束值包含当日。带时区的时间戳使用排他的结束边界。日期汇总与时间采样各有语义，快照无历史覆盖。
- 采集和整合分别报告连续 `collected_through` 与 `integrated_through`。后续页采集失败时，已处理部分仍可整合成功。没有可处理数据时可以报告 `not_run`，遗留待办用 `pending` 表示。
- `ok` 描述调用是否返回，任务另以 `status` 和安全错误码表明成功、部分成功或失败。客户端可订阅 `SyncProgress`，只展示安全的资源、窗口、计数、耗时和状态等元数据。观察者异常不改变数据结果。
- 同步状态、核心回执和渠道待办可持久恢复。每条渠道修订单独整合，失败时保留旧统一结果和渠道证据。正常空响应保留已有源记录。

## 运行数据及验证

运行根目录默认 `~/.health-weave/record/`，可通过 `--runtime-dir` 指定。渠道授权与健康数据分开存储，原始证据和渠道敏感内容加密。核心库和本地报告依赖文件权限与磁盘保护。数据和测试产物留在运行目录。清理与兼容性规则见[运行数据](../agent-guides/runtime-data-zh.md)。

验证使用合成输入、临时存储及密钥替身。真实平台的授权、同步和运行环境验证须另行授权。系统支持按当前整合器显式离线重算。定时同步、webhook、自动规则迁移和跨源合并不在当前能力范围内。

## 离线健康日志

运行 `health-weave --actor CALLER_ID dashboard --account OWNER_ID --timezone Asia/Shanghai`。省略调用者时使用默认账户，属主默认为调用者，时区默认为本机当地时间（返回 `local`）。全局 `--output-dir` 下的 `<account_id>/dashboard/index.html` 是含健康明文的私有单文件，用支持 JavaScript 的浏览器打开。重新导出刷新，连接清理会移除该属主在已登记输出根下的页面，外部副本需自行管理。

应用逐页读取健康与设备的 `all`，并通过新增的 `ops.health.query(entity='legacy_observation', account_id=..., cursor=...)` 读取旧合成观测。此选择器仅支持完整历史，沿用每页上限和 `coverage.next_cursor`。发布前在写锁内复核数据与覆盖修订，快照过期请重试。成功返回路径、属主、两项修订、时区和最新日期，无日期时为 null。

报告日优先，其余按开始时间归日。样本按显式时间、开始加偏移、记录日期依次回退。区间不按午夜拆分。趋势按日计数或按有效数值取算术平均，括号内显示样本数，缺日不连线。整个快照在内存中构建，浏览器也会加载全部数据。
