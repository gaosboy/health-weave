# 仓库工程规范

[English](AGENTS.md)

## 项目目标与当前能力

Health Weave 是面向智能体和家庭的本地多数据源健康系统。每个 `Account` 可以关联连接、拥有统一健康数据并发起操作。`core/` 当前使用合成来源贯通加密归档、Observation 整合、查询、分析和 HTML 报告。已实现 Oura OAuth 绑定；尚未实现 Oura 健康同步和 WHOOP 接入。

开发前阅读[架构](docs/design/architecture.md)、[健康模型](docs/design/health-model.md)、[运行能力](docs/design/runtime.md)和[名词表](docs/glossary.md)。目标设计不代表已实现能力。分层、扩展组件或核心实体改名时同步更新名词表。

`Account` 是唯一系统账户模型。`account_id` 表示数据 Owner，`actor_account_id` 表示发起账户，两者引用同类账户。家庭成员可相互维护数据。`self` 始终指发起账户；选择其他 Owner 不切换身份。

## 实现边界

- `core/language/`：可执行的 Python 模型、接口、单位和验证。配置只保存普通参数，不建立自定义规则语言。
- `core/engine/`：账户、连接、同步、整合、查询、事务和恢复。调用注入的 Link/Merge，不管理全局插件或执行分析器。保留 `service.py` 和 `sync.py`，按实际实现需要再拆分。
- `core/adapters/`：接入与整合适配器。各来源自行管理平台账号、凭据和原始协议，适配器自行装配扩展。
- `core/toolchain/`：公共操作。应用健康读写通过此层进入 Engine。
- `core/applications/`：CLI、API、Skill、分析器和报告。应用侧装配并执行分析组件。
- `core/infrastructure/`：通用 I/O、加密和密钥库，不建立占位子系统。
- `resources/`：全项目共享的静态资源，包括模板、离线指引、样式和图片。共享资源统一放在仓库根目录，不放在应用目录下；消费者需要的资源以 `core.resources` 随包分发，生成文件放入运行目录的 output。此目录不得存放凭据、运行配置、数据库或私人数据。

两端分别在自己的 `plugins.py` 中显式装配扩展。组件声明 `contract_version="1"` 及组件版本，装配时校验接口。`bootstrap()` 只组装依赖，Engine 不发现、安装或加载插件。

发行名、CLI、默认运行根目录和 keyring 服务名使用 `health-weave`；Python 包名为 `core`。开发、测试和执行共用一个项目虚拟环境 `.venv/`。临时打包验证不得在项目中留下额外环境或构建产物。

`ops/` 保存运维和 CI/CD 工具。`ops/skills/` 使用 `SKILL.md.template` 和安装助手打包消费应用的 Agent Skill。产物版本来自 `pyproject.toml`，用户可用能力变化时同步更新模板。仅携带应用 wheel 和使用资源，不打包仓库配置或运行数据。

## 源码与运行文件

源码、测试、平台规范及开发资源纳入版本管理。运行状态独立保存，默认根目录为 `~/.health-weave/record/`，可由 `--runtime-dir` 覆盖。相对的 `--output-dir` 路径以该根目录为基准。`data/` 保存数据库及归档，`output/` 保存报告等产物。本地合成演示可使用被忽略的 `.runtime/`。

模板属于随包资源，生成结果属于 output。运行目录不得进入源码或分发包。可编辑安装会生成 `health_weave.egg-info/`；安装需要的元数据本地保留，由 Git 忽略。过时构建产物直接清理，不纳入版本管理。

所有命令行交互统一使用英文，包括提示、菜单、进度、确认及错误；用户输入的名称和数据保留原文。说明文件及指引页面同时维护英文和中文版本。所有双语文件统一采用以下命名：英文使用不带语言后缀的基础文件名，中文在扩展名前添加 `-zh`，例如 `guide.html` / `guide-zh.html`、`README.md` / `README-zh.md`。默认入口打开英文，两种版本互相提供切换链接；与语言无关的资源共用。

`README.md` 和 `AGENTS.md` 使用英文，配套维护内容一致的 `README-zh.md` 和 `AGENTS-zh.md` 中文版。说明聚焦当前设计及实际能力。

## 平台资料

- Oura：[本地规范](docs/oura-api/openapi.json)、[快照说明](docs/oura-api/README.md)、[官方文档](https://cloud.ouraring.com/v2/docs)。
- WHOOP：[本地规范](docs/whoop-api/openapi.json)、[快照说明](docs/whoop-api/README.md)、[官方文档](https://developer.whoop.com/api/)。

实现 Link 前查阅本地规范并核对官方文档，记录快照、API、映射版本及差异。WHOOP 包含 partner 专用接口，不能据此推断普通用户 OAuth 具备访问权限。

原始规范保留原样。修改规范时检查 JSON、引用及可用的 OpenAPI 语义，不进行无关全文件格式化。JSON 语法检查不等于完整 OpenAPI 校验；WHOOP 的已知缺项见快照说明。

## 数据与工程约束

原始健康响应先可靠归档，再映射候选并整合提交活数据。所有处理限定目标 Owner，保留字段来源、单位转换及选择理由。处理分页、更新、删除、重复、部分失败、重试和恢复。区分授权不足、无数据、未评分和字段缺失。

平台凭据和原始协议仅由 Link 管理。应用不得直接访问适配器、凭据、归档或健康库；显式诊断通过公共操作。真实健康内容、Token、密钥、本地数据库、私人报告和运行配置不得进入 Git、普通日志、夹具或发布包。测试使用合成数据、平台替身及临时目录。真实授权和同步需单独取得用户授权。

发布前，介绍主页、隐私政策和服务条款须与实际授权、保存、共享、删除行为及平台要求一致。占位内容不是最终政策。

## 验证

Python 3.11+，当前文件锁适用于 macOS/Linux。从仓库根目录运行：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m pip check
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
.venv/bin/python -m json.tool docs/whoop-api/openapi.json > /dev/null
```

测试覆盖账户范围、加密及密钥缺失、映射失败、事务回滚、恢复、幂等、来源修订/删除、选源、组件替换、固定分析快照、产物发布及 CLI。交付时核验安装、演示报告及本地文档链接。

默认密钥库为系统 keyring。只有合成演示可显式使用 `demo_keys=True` 或 `--demo-keys`，`demo` 自动启用文件密钥。禁止真实来源使用演示密钥。框架测试不能验证真实 OAuth、平台分页、令牌轮换或完整删除。

## 提交与评审

开始前检查 `git status` 和已有差异，保留无关变更。除非用户明确要求不提交，每个独立完整的逻辑变更（包括文档和配置）均须验证并提交到本地 Git，才能结束任务。完成独立单元后及时提交，不积累无关阶段。常规本地提交无需重复确认。

提交前审查差异和暂存内容，只暂存本次相关文件或片段。禁止提交真实健康数据、凭据、密钥、数据库或生成的私人报告。配置模板仅在确认无敏感信息后纳入版本管理。

结束前检查 Git 状态，报告提交标识、验证结果及相关未提交内容。无法提交时说明原因并保留现场。本地提交不代表允许推送或发布。

提交信息使用简短祈使句，例如 `Add Oura sync client`。拉取请求说明目的、受影响的数据或接口、验证及关联问题。页面改动附截图；模型或同步改动说明兼容性和迁移影响。
