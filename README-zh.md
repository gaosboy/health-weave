# Health Weave

[English](README.md)

Health Weave 是面向智能体和家庭成员的本地多数据源健康系统。保留来源证据，通过公共操作提供统一查询、分析与报告。Oura 和 WHOOP 是计划接入的数据源。

当前可运行流程使用合成来源：采集 → 加密归档 → 映射 → 整合 → 查询 → 分析 → HTML 报告。尚未实现平台 OAuth 和真实健康数据同步，详见[运行能力与限制](docs/design/runtime.md)。

## 安装与运行

需要 Python 3.11+ 和 macOS/Linux。开发、测试和运行共用一个项目环境：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

也可用 `.venv/bin/python -m core` 加相同参数运行。演示创建两个账户，由其中一个作为发起账户维护另一个的数据，生成三条合成静息心率观测（60、70、80 bpm），以及均值为 70 bpm 的 HTML 报告。重复运行复用演示账户和连接。JSON 输出包含报告绝对路径。

演示文件密钥仅适用于合成来源。普通运行使用系统 keyring，密钥不可用时失败。数据库和报告依赖本地权限与磁盘保护，本身不加密。

## 命令与运行数据

全局参数放在子命令前：

```sh
.venv/bin/health-weave --help
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" sources
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID accounts list
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID query --account OWNER_ID
```

`Account` 是唯一系统账户模型。`actor_account_id` 表示发起账户，`account_id` 表示数据 Owner。家庭成员可以相互维护数据，`self` 始终指发起账户。普通健康操作需要有效发起账户；只有首次创建账户可省略。其他命令包括 `connect`、`sync`、`recover`、`explain`、`analyze` 和 `purge`，参数见各命令的 `--help`。

JSON 的 `ok` 表示调用是否正常返回。同步任务还需检查 `status` 和 `errors`；失败或部分成功时 CLI 返回非零退出码。

默认运行根目录为 `~/.health-weave/record/`。`--runtime-dir` 可覆盖；相对的 `--output-dir` 路径以该根目录为基准。

```text
<runtime_root>/
  data/
    core.sqlite3
    providers/<source>/
    archive/<source>/<connection_id>/*.enc
    output-roots.json
    demo-keys/                  # 仅合成演示
    demo-session.json          # 演示账户标识
  output/<account_id>/reports/<cache_key>/
    report.html
    manifest.json
```

运行数据不放入 `core/` 或安装包。项目演示使用被忽略的 `.runtime/`。`output-roots.json` 记录输出位置，供重启后清理；保留对应运行数据期间应保留该索引。

## 项目结构

```text
core/
  language/          # 模型、契约和验证
  engine/            # 账户、持久化、同步、整合与恢复
  adapters/          # 接入与整合适配器
  toolchain/         # 公共操作
  applications/      # CLI/API/Skill、分析器与报告
  infrastructure/    # 文件、加密和密钥库
  bootstrap.py       # 依赖组装
  config.py          # 运行路径
  __main__.py        # python -m core
docs/                # 设计、名词表与平台规范
ops/                 # 运维工具和 Skill 打包
tests/               # 合成数据回归测试
```

适配器和应用分别在自己的 `plugins.py` 中装配普通 Python 组件。Engine 接收适配器实例，不加载插件或执行分析器。API 和 Skill 是受信任的进程内 Python 入口，目前没有 HTTP 服务；版本化 Agent Skill 携带应用安装包，可独立安装。

`health-weave` 是发行名和命令名，`core` 是 Python 包名。可编辑安装会生成被 Git 忽略的 `health_weave.egg-info/` 元数据。使用可编辑安装期间应保留；它不属于源码，安装时可重新生成。

## 验证与扩展

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m pip check
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
.venv/bin/python -m json.tool docs/whoop-api/openapi.json > /dev/null
```

- [设计索引](docs/design/README.md)、[架构](docs/design/architecture.md)、[健康模型](docs/design/health-model.md)和[名词表](docs/glossary.md)。
- [运行示例与限制](docs/design/runtime.md)区分已实现行为与目标设计。
- [工程规范](AGENTS-zh.md)。
- [Oura 规范说明](docs/oura-api/README.md)与 [WHOOP 规范说明](docs/whoop-api/README.md)。

测试使用合成数据和临时目录。真实平台授权及同步需单独取得用户授权，并进行对应平台验证。

## Agent Skill 打包

使用项目环境构建消费数据的 Skill：

```sh
.venv/bin/python ops/skills/build.py
```

生成 `dist/health-weave-<version>.skill.zip`，它是 ZIP 归档，包含 `health-weave/` Skill 目录、应用 wheel 和安装助手。将目录解压到 Agent 的 Skill 位置；Agent 按照 `SKILL.md`，在该目录运行 `python3 scripts/install.py` 即可安装，无需源码仓库。安装复用一个 `~/.health-weave/runtime/` 环境，并下载 Python 依赖；记录默认保存在 `~/.health-weave/record/`。

使用说明维护在 `ops/skills/SKILL.md.template` 中；构建时生成 `SKILL.md`，应用与 Skill 版本统一读取 `pyproject.toml`。模板随实际能力同步维护。当前包支持合成来源、同步、查询、报告及个性化数据消费脚本，尚不支持 Oura/WHOOP 授权。构建产物由 Git 忽略。
