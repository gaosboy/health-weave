# Repository Guidelines

## 项目目标与当前状态

本项目正在从 Oura 专用应用转向面向智能体的多数据源健康系统，首期支持 Oura 和 WHOOP。一个家庭可有多个 `Account`，各自关联来源、拥有统一健康数据并发起调用；实际数据范围受平台能力及用户授权约束。

当前 `health_app/` 已实现第一轮运行时框架：合成来源贯通账户、连接、加密归档、Observation 整合、查询、分析和 HTML 产物。实际能力及限制见[本轮交付说明](docs/design/04-multi-source/runtime-framework.md)，本轮计划见[实施计划](docs/superpowers/plans/2026-11-26-runtime-framework.md)。Oura/WHOOP 接入尚未实现，Oura 专用应用由独立仓库 [oura-for-agent](https://github.com/gaosboy/oura-for-agent) 维护，本地为 `../OuraApp/`。后续开发依据当前架构及对应实施计划，不执行已标记过时的计划。

## 设计与名词依据

- [当前架构设计](docs/design/04-multi-source/multi-source-architecture.md)：组件边界、源码与运行目录、数据流程及验收。
- [统一健康数据模型](docs/design/04-multi-source/unified-health-model.md)：实体、字段语义、单位和来源映射。
- [项目名词表](docs/glossary.md)：分层、扩展组件和核心实体的统一名称。
- [设计演进索引](docs/design/README.md)：历史方案与当前方案的适用范围。

`Account` 是唯一用户账户模型，`account_id` 表示数据 Owner，`actor_account_id` 表示发起账户，两者引用同类账户。首期保留家庭共享维护；`self` 指当前发起账户，操作家人数据不切换身份。新分层、组件或核心实体改名时更新名词表；通用技术词汇不逐项入表。

## 开发边界与目标结构

当前职责划分如下；未用到的目录按需创建，不建立占位子系统：

- `health_app/language/`：运行时导入的 Python 模型、接口、单位与验证函数；配置只保存普通参数，不建立自定义规则解释器。
- `health_app/engine/`：账户、连接、同步、整合、查询、事务及恢复；调用注入的 Link/Merge，不管理全系统插件或执行分析器。
- `health_app/adapters/`：接入与整合两类适配器，适配器侧自行装配扩展；各渠道独立管理平台账号、授权和原始协议。
- `health_app/toolchain/`：统一公共操作；应用健康读写通过此处进入 Engine。
- `health_app/applications/`：按 CLI、API、Skill、分析器和报告组织，应用侧装配和执行分析组件。
- `health_app/infrastructure/` 与 `resources/`：通用技术能力及随包发布的模板、静态资源和迁移文件。

源码、平台资料、测试及开发工具纳入版本库；运行状态与产物使用独立运行根目录。项目本地演示数据可放在被 Git 忽略的 `.runtime/`，例如 `--runtime-dir "$PWD/.runtime/demo"`。默认运行根目录为 `~/.local/share/health-app/`，`--runtime-dir` 可覆盖，`--output-dir` 相对该根目录解析；`data/` 保存数据库/归档，`output/` 保存报告等产物。模板属于开发资源，生成结果属于 output；不将运行目录放入源码包或分发包。

当前 Engine 为 `service.py` 和 `sync.py`，不为对齐目标目录图提前拆空模块。扩展在两端 `plugins.py` 显式装配，声明 `contract_version="1"` 及组件版本；装配时校验接口。`bootstrap()` 只做依赖组装，Engine 不发现、安装或加载插件。

Oura 专用应用及其测试、Skill 构建工具、依赖和配置模板不属于本仓库。新开发不得导入 `../OuraApp/` 的包，也不继承旧 Link/Core/Action 分层、激活账号机制、配置优先级或 Oura 专用命令作为新架构约束。参考旧行为时查阅独立仓库的 README；不清理或迁移旧项目的私人配置、数据库、报告、密钥和虚拟环境。

## 平台资料

- Oura：本地 [OpenAPI 快照](docs/openapi-1.43.json)、[导出文档](docs/oura-api/README.md)，线上为 https://cloud.ouraring.com/v2/docs。
- WHOOP：本地 [OpenAPI specification](docs/whoop-api/openapi.json) 及[快照说明](docs/whoop-api/README.md)，开放平台文档为 https://developer.whoop.com/api/。

实现每个 Link 前查阅本地规范并核对线上官方文档，记录所用快照/API/映射版本及差异。WHOOP 规范也含 partner 专用接口，不能把它们当成普通用户 OAuth 可访问能力。原始规范保留原样；修改规范时验证 JSON、引用及可用的 OpenAPI 语义检查，不进行无关全文件格式化。

`scripts/export_openapi.py` 目前只维护 Oura 文档导出，其默认输入及生成说明均针对 Oura；不要直接用于 WHOOP 后宣称已经生成正确的 WHOOP 文档。扩展文档工具属于确认开发后的独立任务。

## 数据与工程约束

原始健康响应先可靠归档，再映射候选并整合提交统一活数据。所有处理按目标 Owner 限定，保留字段来源、单位转换及选择依据，处理分页、更新、删除、重复、部分失败、重试和恢复。授权不足、无数据、未评分和字段缺失应明确区分。

平台凭据及原始协议只由 Link 管理；应用不直接访问适配器、凭据、归档或健康库，显式诊断走公共操作。真实健康内容、Token、密钥、本地数据库、私人报告和运行配置不得进入仓库、普通日志、夹具或发布包。测试使用合成数据、平台替身和临时目录；真实授权/同步需单独取得用户授权。

介绍主页、隐私政策和服务条款在发布前须与实际授权、保存、共享和删除能力一致，并核对平台要求；占位内容不作为最终政策。

## 验证命令

Python 3.11+，当前文件锁实现适用于 macOS/Linux。从仓库根目录安装和验证；已有私人环境不覆盖，使用单独虚拟环境：

```sh
python3 -m venv .venv-framework
.venv-framework/bin/python -m pip install -e .
.venv-framework/bin/python -m unittest discover -s tests
.venv-framework/bin/health-app --runtime-dir "$PWD/.runtime/demo" demo
python3 -m json.tool docs/openapi-1.43.json > /dev/null
python3 -m json.tool docs/whoop-api/openapi.json > /dev/null
python3 scripts/export_openapi.py
```

Oura 文档导出会更新 `docs/oura-api/`；需要验证导出结果时可先指定临时输出目录。WHOOP 的本地引用检查和已知规范缺项见快照说明，不能把 JSON 语法检查称为完整 OpenAPI 校验。

框架测试覆盖账户范围、加密及密钥缺失、映射失败、事务回滚、恢复、幂等、来源修订/删除、策略选源、扩展替换、固定分析快照、产物发布和 CLI。默认使用系统 keyring；仅合成来源演示可显式使用 `demo_keys=True` 或 `--demo-keys`，`demo` 命令自动启用演示密钥，禁止将该模式用于真实来源。真实 OAuth、平台分页/令牌轮换及完整删除能力尚待后续实现，不能将框架测试当成平台联调。

交付验证检查完整测试、独立环境安装、演示报告及文档链接；本仓库不包含旧 Oura 应用测试。旧 Oura 授权体验基线见架构和独立 Oura 仓库的使用说明。

## 提交与评审

项目已启用 Git 版本管理。除非用户明确要求暂不提交，每个独立、完整的变更（包括代码、文档和配置）都必须在完成相应验证后提交到本地 Git，再结束本次任务；无需为常规本地提交重复征求确认。每完成一个可独立验证的逻辑变更就立即验证并提交，不要等到整个多阶段任务结束；架构设计、计划和文档同样适用。每次工作结束前检查 Git 状态，确保所有未被忽略的本次变更均已提交；如有无法提交的内容，说明原因。提交以逻辑变更为单位，不要求每次保存文件都提交。

- 开始工作前检查 `git status` 和已有差异，区分本次变更与已有未提交内容。
- 提交前审查差异和暂存区，明确暂存本次任务涉及的文件或片段；不要将无关的已有变更一并提交，也不要覆盖或丢弃它们。
- 禁止提交真实健康数据、令牌、密钥、本地数据库和生成的私人报告；环境配置文件仅在确认是无敏感信息的模板时纳入版本管理。
- 完成后报告提交标识、验证结果和仍未提交的相关内容；若提交受阻，说明原因并保留工作现场。本地提交不代表已推送，推送或发布按用户授权执行。

提交信息使用简短祈使句，例如 `Add Oura sync client`。拉取请求应说明目的、受影响的数据类型或接口、验证结果及关联问题；涉及页面时附截图，涉及模型或同步行为时说明兼容性和迁移影响。
