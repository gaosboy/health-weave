# 仓库指南

[English](AGENTS.md)

## 项目与当前范围

Health Weave 是面向智能体和家庭的本地多数据源健康系统。合成演示贯通加密归档、Observation 整合、查询、分析和 HTML 报告。已实现 Oura OAuth 绑定与串行渠道优先健康同步；WHOOP 和 Apple Health 连接器尚未实现。完整渠道数据先持久化，再映射到统一模型。目标设计不代表已实现能力；判断支持范围时查阅[运行能力](docs/design/runtime.md)。

`Account` 是唯一系统账户模型。`account_id` 表示数据 Owner，`actor_account_id` 表示调用者。家庭成员可相互维护数据。`self` 始终指调用者，选择其他 Owner 不切换身份。所有处理限定目标 Owner。

## 所有任务适用的规则

- 开始前检查 Git 状态和已有差异，保留无关变更。
- 应用通过 ToolChain 公共操作访问健康数据。仅 Link 管理平台凭据和原始协议。原始健康响应先可靠归档，再映射和提交活数据。
- 真实健康内容、Token、密钥、数据库、私人报告及运行配置不得进入 Git、普通日志、夹具或发布包。测试使用合成数据、平台替身及临时目录。真实授权和同步需另行取得用户授权。
- 运行状态独立于源码和分发包。默认根目录为 `~/.health-weave/record/`，合成演示可使用被忽略的 `.runtime/`。正常使用系统 keyring，演示密钥仅用于合成来源。
- 使用 Python 3.11+ 和 macOS/Linux，开发、测试及执行共用项目 `.venv/`。发行名、CLI、运行基础目录及 keyring 服务名使用 `health-weave`，Python 包名为 `core`。
- 任意功能开发或行为变更均须执行[独立开发与评估](docs/agent-guides/independent-evaluation-zh.md)。实现前先在独立 Session 启动评估子任务，由评估智能体先写评估合约和正常、异常用例。开发与评估智能体仅通过本地交接文档传递信息，双方隔离对话上下文和记忆。只交付评估通过的候选版本。
- 除非用户明确要求不提交，每个完整逻辑变更须验证、审查差异和暂存内容并本地提交，只暂存相关文件。结束前检查 Git 状态，报告提交标识、验证及剩余变更。无法提交时说明原因并保留现场。本地提交不代表允许推送或发布。

## 仓库目录

| 一级目录 | 用途 / 目录说明 |
| --- | --- |
| `core/` | Python 实现：Language 契约、Engine、适配器、ToolChain、应用、基础设施及依赖装配。分层边界见下方架构任务指南。 |
| [docs/](docs/README.md) | 设计、运行行为、名词表、平台资料及任务指南。 |
| `ops/` | 运维工具；当前为[消费 Skill 打包](ops/skills/README.md)。 |
| [resources/](resources/README.md) | 共享静态使用资源，以 `core.resources` 随包分发。 |
| [tests/](tests/README.md) | 合成回归测试和本地测试状态维护工具。 |

需要导航的目录在自身 `README.md` 中说明文件和功能。`core/` 等纯代码目录、`dist/` 等生成目录和简单素材目录无需 README，不逐目录机械创建。

## 按任务读取详细说明

先读本入口，再选择下表对应指南，最后按指南中的聚焦引用读取资料。不必重复读取两种语言，也不预加载所有指南或全部设计文档。跨边界任务组合读取相关指南。[指南目录索引](docs/agent-guides/README.md)列出两种语言。

| 任务 | 详细指南 |
| --- | --- |
| 开发功能或改变行为 | [独立开发与评估](docs/agent-guides/independent-evaluation-zh.md) |
| 修改分层、模型、账户语义或扩展契约 | [架构与契约](docs/agent-guides/architecture-zh.md) |
| 实现或修改 Link、渠道整合器、OAuth、同步或平台规范 | [来源接入](docs/agent-guides/source-integration-zh.md) · [Oura 用例](docs/agent-guides/oura-integration-case-zh.md) |
| 修改 CLI/API/Skill 操作、分析器、报告或使用资源 | [应用与报告](docs/agent-guides/applications-zh.md) |
| 修改存储、路径、加密、恢复、purge 或本地维护 | [运行数据与安全](docs/agent-guides/runtime-data-zh.md) |
| 选择并执行检查，验证安装、演示或文档 | [验证](docs/agent-guides/verification-zh.md) |
| 打包发布、评审变更或维护仓库文档 | [交付与文档](docs/agent-guides/delivery-zh.md) |

## 文档规约

CLI 提示、菜单、进度、确认及错误统一使用英文，用户输入的名称/数据保留原文。双语文件英文使用基础文件名，中文在扩展名前加 `-zh`。默认入口打开英文，语言版本相互链接，语言无关资源共用。

根目录 `README.md`、`AGENTS.md` 使用英文，分别配套内容一致的 `README-zh.md`、`AGENTS-zh.md`。`docs/agent-guides/` 的任务指南同样配套英文和 `-zh.md` 中文版。所有子目录 README 仅使用英文。双语版本同步维护；入口保持精简，详细规约放入对应指南。分层、扩展组件或核心实体改名时同步更新[名词表](docs/glossary.md)。
