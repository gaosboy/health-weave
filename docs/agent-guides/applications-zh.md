# 应用与报告

[English](applications.md) · [入口](../../AGENTS-zh.md)

修改 CLI/API/Skill 操作、分析器、报告或使用资源时读取。

## 公共操作

应用健康读写经 `core/toolchain/operations.py` 进入 Engine，不直接访问适配器、凭据、归档或健康数据库。显式诊断同样使用公共操作。`core/applications/commands.py` 按显式操作白名单分发；API 与 Skill 是受信任进程内入口，不是远程认证服务。

CLI 提示、菜单、进度、确认及错误统一使用英文，用户输入的名称和数据保留原文。

CLI 参数、请求、任务及结果保持调用者与目标 Owner 分离。`self` 始终解析为调用者。JSON 的 `ok` 表示调用是否返回；同步任务另有 `succeeded` / `partial` / `failed` 状态及安全错误码。不得返回原始平台错误或携带凭据的 URL。

Oura 临时回环回调服务与进程内 API 不同。授权 UI 使用公共授权操作；凭据边界见[来源接入](source-integration-zh.md)，交互流程见[绑定说明](../oura-api/binding.md)。

## 同步显示

`oura sync` 默认使用人类可读输出：串行逐请求进度写入 stderr，资源汇总写入 stdout。`--json` 保留结构化结果并关闭进度；通用 sync/API 仍输出 JSON。采集与整合独立显示，partial/failed 保持非零退出，Oura 同步中断返回 130。前景/背景色仅用于 TTY 流；存在 `NO_COLOR` 或 `TERM=dumb` 时禁用，重定向保持纯文本。

通过 `ops.sync.run(progress=callback, ...)` 订阅 Language 的 `SyncProgress` 元信息。仅展示安全的资源、窗口、页码、尝试号、状态、大小、耗时和计数。不输出载荷、上游 ID、Token、请求 URL、游标或原始异常。Engine/Link 发出元信息，应用负责渲染。普通观察者/输出异常不得改变同步或触发重试；回调在写锁外执行。Link 通过 `describe()["progress_events"]` 声明支持可选 collect progress 关键字，保留旧适配器签名。

## 分析与发布

应用在自己的 `plugins.py` 中装配分析器和渲染器，Engine 不运行它们。组件遵守 Language 接口，声明契约/组件版本，装配时校验。

分析器消费同一 Owner、同一窗口的固定公共查询快照。结果元信息必须与输入账户及修订一致。缓存键和报告清单保留 Owner、输入数据/覆盖修订、组件版本及相关参数。原子发布前在发布锁内复查修订，拒绝过期输入，核验缓存元信息和内容哈希。

报告和导出的指引属于运行 output，不属于源码或随包资源。当前报告为本地 HTML 和清单，没有自动上传或分享。路径、清理登记及隐私限制见[运行数据](runtime-data-zh.md)。

## 共享资源与消费说明

共享模板、离线指引、样式及图片统一放在仓库根目录 `resources/`，不放在应用下。消费者需要的资源以 `core.resources` 分发，已有文件见[资源索引](../../resources/README.md)。不得在此保存凭据、运行配置、数据库或私人数据。双语页面英文使用基础文件名，中文在扩展名前加 `-zh`；默认入口打开英文，提供双向语言切换并共用素材。

用户可用能力变化时，按需同步根 README 双语版本、运行能力说明及 `ops/skills/SKILL.md.template`。消费说明须描述已实现操作。打包及政策检查见[交付](delivery-zh.md)，应用/组件/资源测试见[测试索引](../../tests/README.md)。
