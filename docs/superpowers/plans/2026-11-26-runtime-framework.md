# 第一轮运行时框架实施计划

> 执行方式：本会话按任务依次实现，先写行为测试，再实现、验证并提交。用户已授权正式开发；本计划替代旧计划在本轮范围内的安排。

**Goal:** 用合成数据完成账户 → 连接 → 归档 → 映射 → 整合提交 → 查询 → 分析 → output 的真实本地闭环。

**Architecture:** Language 使用可执行 Python 类型与 Protocol；Engine 接收适配器实例，只维护数据流程；应用侧装配分析与报告。归档加密、SQLite 事务及运行根目录独立，所有健康操作经过 ToolChain。

**Tech Stack:** Python 3.11+、标准库 dataclasses/SQLite/unittest、cryptography Fernet；系统密钥库使用 keyring，离线示例只允许合成来源使用显式演示密钥存储。

**Spec:** [架构](../../design/04-multi-source/multi-source-architecture.md)、[健康模型](../../design/04-multi-source/unified-health-model.md)。

## 范围与约束

- 只实现本轮闭环需要的 Observation 实体，不声称覆盖全部健康模型。
- 示例来源明确命名为 demo，不伪装成 Oura/WHOOP，也不触发真实授权或网络请求。
- Account 同时承担 Owner 和发起身份；actor_account_id 和目标 account_id 分别记录，self 不随目标改变。
- 所有持久状态位于独立运行根目录；data 保存状态，output 保存按 Owner 分组的产物。
- 先持久归档再映射；来源头、活数据、血缘和批次应用回执同一事务提交；重复来源事实不重复生成事件。
- 扩展装配在 adapters/plugins.py 与 applications/plugins.py，Engine 不加载插件、不导入应用。
- 第一轮提供历史/范围的示例窗口和恢复，不承诺平台增量、完整保留政策、全部删除/迁移及远程认证。

## Task 1：Language、运行路径与可靠归档

**Files:** `health_app/language/{models,interfaces,policies}.py`、`health_app/language/health/observation.py`、`health_app/{config,__init__}.py`、`health_app/infrastructure/{files,archive,keys}.py`、`pyproject.toml`、`tests/test_language.py`、`tests/test_archive.py`。

**Interfaces:** `RuntimePaths.resolve(root)`；类型化 Account/RequestContext/Connection/Observation/Candidate/HealthRecord；`ArchiveStore.write/read/batches/scan`；`SourceAdapter.fetch/normalize`、`MergeAdapter.merge`、`Analyzer.run`。

- [x] 写测试并运行到失败：拒绝无时区时间、非有限观测值和反向窗口；路径与源码分离；归档密文可重读、篡改失败、缺密钥不重建、跨账户引用被拒绝。
- [x] 实现 frozen dataclass 及纯验证函数；明确 ISO UTC 时间和单位；归档按连接加密保存，采用原子写入和持久确认，普通异常不带载荷。
- [x] 系统 keyring 为默认密钥端口；只在合成 demo 模式可用权限受限的演示文件密钥，文档明确保护边界。
- [x] 运行 `python -m unittest discover -s tests -p 'test_language.py'` 和 `test_archive.py`，审查后提交。

## Task 2：Engine、SQLite、适配器与公共操作

**Files:** `health_app/engine/{service,sync}.py`、`health_app/engine/storage/{repository,schema}.py`、`health_app/adapters/{plugins,link/demo,merge/observation}.py`、`health_app/toolchain/operations.py`、`health_app/bootstrap.py`、`tests/test_pipeline.py`。

**Interfaces:** `bootstrap(root, key_store=None, link_factories=None, merge_factories=None)` 返回绑定上下文前的 Runtime；`runtime.operations(actor_account_id)` 返回公共操作；支持账户、连接、同步、查询、解释、恢复与连接数据清除。

- [x] 写失败行为测试：两个账户及交叉家庭查询、自身别名、连接归属、独立私有连接记录、重复事实稳定 ID/修订。
- [x] 写故障测试：归档失败不推进；映射失败可恢复；Merge 非法账户或提交失败不产生部分活数据；新组件通过两端装配加入，不改 Engine。
- [x] 实现 SQLite 核心库、任务与回执；运行根目录文件锁；已归档批次幂等登记/恢复，基于已应用来源和当前变更准备完整候选。
- [x] 实现合成 Observation Link 和按语义/优先级选源的 Merge；血缘包含证据、映射、策略、Merge 版本与选择原因。
- [x] 运行 Language、归档及 pipeline 测试，审查后提交。

## Task 3：应用、产物与 CLI/API/Skill 闭环

**Files:** `health_app/applications/{plugins,commands}.py`、`applications/{cli,api,skill}/`、`applications/analyzers/summary.py`、`applications/reports/html.py`、`applications/common/output.py`、`health_app/__main__.py`、`tests/test_applications.py`。

**Interfaces:** 应用装配 `summary` Analyzer 与 HTML renderer；`run_analysis(ops, account_id, start, end)` 经公共查询取固定快照；CLI/API/Skill 分发统一请求，CLI `demo` 演示完整流程。

- [x] 写失败测试：合成观测生成手算统计和自包含报告；元信息保留 actor/Owner 及输入修订；换目标不换 self；脚本与 API 适配返回同一结果。
- [x] 写产物与 CLI 测试：output 路径按 Owner 隔离，拒绝逃逸路径；失败不发布半份文件；CLI 子进程 demo、重启后读取、错误退出码、无真实网络。
- [x] 实现最小应用扩展，分析在应用侧执行，产物使用临时目录及原子发布；缓存按数据与覆盖修订检查。
- [x] 运行全部测试和真实临时目录 CLI 演示，审查后提交。

## Task 4：交付说明与整体检查

**Files:** `README.md`、`AGENTS.md`、本计划及第一轮交付说明。

- [x] 记录实际安装、测试、CLI/API/Skill 示例；区分本轮框架和未实现的平台/生产能力；替换“等待确认”状态。
- [x] 验证默认系统密钥库与显式 demo 密钥模式边界、两端扩展替换、运行目录权限和打包内容。
- [x] 运行完整测试、构建安装验证与端到端演示；检查归档未改动、无私有数据/密钥暂存，更新计划完成状态后提交。


## 验证记录与实现边界

2026-11-26，在 macOS ARM64、Python 3.15.2 上完成；依赖实装为 cryptography 50.0.2、keyring 25.7.0。Python 3.11+ 为声明的最低版本，本轮未运行版本矩阵。

- 仓库环境 `.venv/bin/python -m unittest discover -s tests`：43 项通过，包含原有文档工具测试。未修改原有虚拟环境或私人配置。
- 在 `/tmp/health-framework-verify.g7M5cz/venv` 新建独立环境，`pip install .` 成功；构建最新 wheel，再从该 wheel 强制安装，`pip check` 通过。没有全局安装。
- 在仓库外确认 `health_app.__file__` 来自新环境的 site-packages，预先导入已安装包后补充仓库路径以加载开发工具 scripts，再运行完整 43 项测试：通过。文档工具有意不包含在安装包中。
- 已安装 CLI 的 `demo`、重启复用、跨 Owner 查询、自身查询通过；合成观测 3 条、均值 70 bpm、发起账户自身 0 条。数据目录 0700，数据库及报告文件 0600。
- wheel 仅包含 health_app 和分发元信息，共 47 项，无旧程序、数据库、密钥、归档或生成报告。`git diff 3e2e31d --exit-code -- archive/ docs/oura-api/ docs/whoop-api/ docs/openapi-1.43.json` 无差异。
- 交付说明中的 3 个 Python 示例在独立安装环境、专用临时目录执行通过，第二来源选值为 65、75、85。
- 本次涉及的 7 份 Markdown 本地链接全部有效；两份平台规范 JSON 语法检查通过，未将此称为完整 OpenAPI 语义验证。
- 代码审查发现并修正回执降级、不兼容来源重建、单坏批次阻塞、撤下记录残留、源码 output 路径和自定义输出清理遗漏；针对性复审未发现阻塞问题。

本轮交付范围和后续能力见[框架交付说明](../../design/04-multi-source/runtime-framework.md)，尤其是平台接入、完整账户生命周期、密钥销毁/平台断开、映射迁移、分页/水位、自动重试及远程认证尚未完成。连接 purge 不是全部物理擦除。所有演示和故障注入只使用合成数据及临时目录。
