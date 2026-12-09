# 应用与报告

[English](applications.md) · [入口](../../AGENTS-zh.md)

修改 CLI/API/Skill 操作、分析器、报告或使用资源时读取。

## 公共操作

应用健康读写经 `core/toolchain/operations.py` 进入 Engine，不直接访问适配器、凭据、归档或健康数据库。显式诊断同样使用公共操作。`core/applications/commands.py` 按显式操作白名单分发；API 与 Skill 是受信任进程内入口，不是远程认证服务。

CLI 提示、菜单、进度、确认及错误统一使用英文，用户输入的名称和数据保留原文。

CLI 参数、请求、任务及结果保持调用者与目标 Owner 分离。`self` 始终解析为调用者。JSON 的 `ok` 表示调用是否返回；同步任务另有 `succeeded` / `partial` / `failed` 状态及安全错误码。不得返回原始平台错误或携带凭据的 URL。

Oura 临时回环回调服务与进程内 API 不同。授权 UI 使用公共授权操作；凭据边界见[来源接入](source-integration-zh.md)，交互流程见[绑定说明](../oura-api/binding.md)。

## 分析与发布

应用在自己的 `plugins.py` 中装配分析器和渲染器，Engine 不运行它们。组件遵守 Language 接口，声明契约/组件版本，装配时校验。

分析器消费同一 Owner、同一窗口的固定公共查询快照。结果元信息必须与输入账户及修订一致。缓存键和报告清单保留 Owner、输入数据/覆盖修订、组件版本及相关参数。原子发布前在发布锁内复查修订，拒绝过期输入，核验缓存元信息和内容哈希。

报告和导出的指引属于运行 output，不属于源码或随包资源。当前报告为本地 HTML 和清单，没有自动上传或分享。路径、清理登记及隐私限制见[运行数据](runtime-data-zh.md)。

## 共享资源与消费说明

共享模板、离线指引、样式及图片统一放在仓库根目录 `resources/`，不放在应用下。消费者需要的资源以 `core.resources` 分发，已有文件见[资源索引](../../resources/README.md)。不得在此保存凭据、运行配置、数据库或私人数据。双语页面英文使用基础文件名，中文在扩展名前加 `-zh`；默认入口打开英文，提供双向语言切换并共用素材。

用户可用能力变化时，按需同步根 README 双语版本、运行能力说明及 `ops/skills/SKILL.md.template`。消费说明须描述已实现操作。打包及政策检查见[交付](delivery-zh.md)，应用/组件/资源测试见[测试索引](../../tests/README.md)。
