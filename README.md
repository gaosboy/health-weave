# Health Weave

面向智能体和家庭成员的本地多数据源健康系统。保留来源证据，通过统一健康模型和公共操作提供查询、分析与报告。Oura、WHOOP 是后续接入目标。

第一轮已完成可运行框架：合成来源 → 加密归档 → 映射 → 整合提交 → 查询 → 分析 → HTML 报告。`demo` 不访问平台或读取现有私人数据；实际平台授权、同步及完整健康模型尚未实现。

## 安装与演示

需要 Python 3.11+，当前支持 macOS/Linux。使用项目独立虚拟环境：

```sh
python3 -m venv .venv-framework
.venv-framework/bin/python -m pip install -e .
.venv-framework/bin/health-app --runtime-dir "$PWD/.runtime/demo" demo
```

也可运行 `.venv-framework/bin/python -m health_app --runtime-dir "$PWD/.runtime/demo" demo`。命令输出 JSON，包含发起账户、目标 Owner、同步结果和报告绝对路径。演示创建爸爸和妈妈两个账户，以爸爸身份维护妈妈的数据，生成 3 条合成静息心率观测（60、70、80 bpm），报告均值为 70 bpm。重复执行复用账户和连接，健康实体 ID 保持稳定。

`demo` 显式使用仅适合合成数据的文件密钥。普通运行默认使用系统 keyring；密钥不可用时失败，不降级到明文。核心 SQLite 和报告依赖本地权限及磁盘保护，不能把演示密钥模式用于真实健康数据。

## 运行目录与命令

默认根目录为 `~/.local/share/health-app/`，可用 `--runtime-dir` 覆盖：

```text
<runtime_root>/
  data/
    core.sqlite3                 # 账户、连接、活数据、来源头、任务及回执
    providers/<source>/          # 合成来源独立的绑定记录
    archive/<source>/<connection_id>/*.enc
    output-roots.json            # 已使用输出位置，供重启后清理
    demo-keys/                   # 仅演示模式
    demo-session.json            # 仅 demo 命令保存演示账户标识
  output/<account_id>/reports/<cache_key>/
    report.html
    manifest.json
```

`--output-dir` 可单独指定输出目录，相对路径以运行根目录为基准。运行数据不得放入 `health_app/` 或安装包。本地演示使用被 Git 忽略的 `.runtime/demo/`；源码与运行数据分别保存。

CLI 全局参数放在子命令之前，实际标识使用 demo 返回值：

```sh
.venv-framework/bin/health-app --help
.venv-framework/bin/health-app --runtime-dir "$PWD/.runtime/demo" sources
.venv-framework/bin/health-app --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID accounts list
.venv-framework/bin/health-app --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID query --account OWNER_ID
```

账户统一为 `Account`。`actor_account_id` 是发起账户，`account_id` 是数据 Owner；家庭共享允许不同，`self` 永远指发起账户。普通健康操作要求显式发起账户；首次创建账户可省略。CLI 还提供 `connect`、`sync`、`recover`、`explain`、`analyze` 和 `purge`，参数见各命令 `--help`。JSON 中的 `ok` 表示调用是否正常返回；同步状态还需检查 `status` 和 `errors`，失败或部分成功时 CLI 返回非零退出码。

## 开发与扩展

```text
health_app/
  language/          # 可执行的模型、Python 接口、语义和策略验证
  engine/            # 编排、核心持久化、事务、查询及恢复
  adapters/          # Link/Merge 扩展及适配器侧装配
  toolchain/         # 面向调用者的公共操作
  applications/      # CLI/API/Skill、分析器、报告及应用侧装配
  infrastructure/    # 文件、加密和密钥库
  bootstrap.py       # 路径和依赖组装
docs/                # 设计、名词表及 Oura/WHOOP 平台资料
scripts/             # OpenAPI 文档工具
tests/               # 框架与文档工具测试
```

扩展是普通 Python 组件，分别在 `adapters/plugins.py` 和 `applications/plugins.py` 显式装配，Engine 不加载插件。API 和 Skill 当前为共享请求协议的 Python 入口，不含 HTTP 服务或可安装的 Skill 分发包。公共操作、扩展示例、存储语义和本轮限制见[框架交付说明](docs/design/04-multi-source/runtime-framework.md)。

## 验证与设计资料

```sh
.venv-framework/bin/python -m unittest discover -s tests
python3 -m json.tool docs/openapi-1.43.json > /dev/null
python3 -m json.tool docs/whoop-api/openapi.json > /dev/null
```

- [架构设计](docs/design/04-multi-source/multi-source-architecture.md)、[统一健康模型](docs/design/04-multi-source/unified-health-model.md)、[项目名词表](docs/glossary.md)。
- [第一轮交付说明](docs/design/04-multi-source/runtime-framework.md)、[本轮实施计划](docs/superpowers/plans/2026-11-26-runtime-framework.md)、[工程约束](AGENTS.md)。
- [设计索引](docs/design/README.md)。Oura 专用应用独立维护于 [oura-for-agent](https://github.com/gaosboy/oura-for-agent)，本仓库不包含旧应用。
- Oura：[本地规范](docs/openapi-1.43.json)、[导出文档](docs/oura-api/README.md)、[官方文档](https://cloud.ouraring.com/v2/docs)。
- WHOOP：[本地规范](docs/whoop-api/openapi.json)、[快照说明](docs/whoop-api/README.md)、[官方文档](https://developer.whoop.com/api/)。

`scripts/export_openapi.py` 当前只负责 Oura 文档导出。真实平台接入时另行核对授权、API 与映射版本；合成演示不代表已完成平台联调。
