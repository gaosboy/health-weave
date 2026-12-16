# Health Weave

[English](README.md)

Health Weave 是面向智能体和家庭成员的本地多数据源健康系统。保留来源证据，通过公共操作提供统一查询、分析与报告。已支持 Oura 绑定与渠道优先健康同步；[Apple Health 接收服务](docs/apple-health-api/README.md)支持本地客户端上传。WHOOP 仍为计划接入。

Oura 已支持 OAuth 绑定，以及串行采集 → 加密归档 → Oura 渠道模型入库 → 映射 → 统一整合 → 查询。独立合成演示覆盖分析与 HTML 报告，详见[运行能力与限制](docs/design/runtime.md)。

## 安装与运行

需要 Python 3.11+ 和 macOS/Linux。开发、测试和运行共用一个项目环境：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

也可用 `.venv/bin/python -m core` 加相同参数运行。演示创建两个账户，由其中一个作为发起账户维护另一个的数据，生成三条合成步数观测（60、70、80 步），以及均值为 70 步的 HTML 报告。重复运行复用演示账户和连接。JSON 输出包含报告绝对路径。

演示文件密钥仅适用于合成来源。普通运行使用系统 keyring，密钥不可用时失败。核心统一数据库和报告依赖本地权限与磁盘保护，本身不加密；原始归档和 Oura 渠道载荷加密保存。

## 关联 Oura

在用户自己控制的本地交互终端运行，不使用演示密钥：

```sh
.venv/bin/health-weave oura bind
.venv/bin/health-weave oura status
.venv/bin/health-weave oura guide
```

首次使用向导会创建默认主用户 Account；已有账户的运行目录需要选择默认账户。随后单独选择数据所属账户。每个 Account 关联一个 Oura 用户，多个 Account 的授权独立保留。在 `oura` 前使用 `--actor ACTOR_ID` 指定调用者，在 `bind` 后使用 `--account OWNER_ID` 指定 Owner。新增家人时先运行 `--actor ACTOR_ID accounts create "姓名"`。

命令行交互统一使用英文，说明与指引维护中英文版本。在浏览器授权页自主选择允许共享的数据。授权 URL 不携带 `scope`，程序不限定权限列表，可用选项由 Oura 应用配置决定。确认用户身份仍需个人资料访问权限；身份和资源权限按实际 API 响应校验，保留 Token scope 元信息但不据此断定端点拒绝访问。Allow all（全部授权）可按需选择，不强制开启。向导分三步显示应用凭据、浏览器授权和账号保存，支持终端颜色（遵循 `NO_COLOR`）与回调等待进度；本机已保存的应用可直接复用加密凭据。按向导询问注册 Oura 应用；[中文离线注册指引](resources/oura-registration-zh.html)与[英文版](resources/oura-registration.html)可互相切换，共用四张截图。`oura guide` 默认打开英文，`oura guide --language zh` 打开中文，两者都会导出双语页面、样式和图片以供离线浏览。回调地址登记为 `http://localhost:8765/callback`，使用 `oura bind --port PORT` 时以终端显示的新地址为准。这与 OuraApp 一致；已登记旧路径 `/oura/callback` 的应用可显式使用 `oura bind --callback-path /oura/callback`，路径必须完全匹配。在本地终端输入 Client ID 和 Secret，Secret 隐藏输入后显示首尾各四个字符的掩码确认（`abcd-********-wxyz`），不足九位时全部隐藏；确认时输入 `r` 可重新填写，包括复用已有应用时。程序去除首尾粘贴空白，拒绝内部空白与控制字符，仅保存确认后的值。不要发送给智能体或粘贴回调 URL。程序倒计时 5 秒打开授权页，成功后页面倒计时 3 秒尝试关闭，服务倒计时 5 秒释放临时回环监听；拒绝、取消、超时或失败也会关闭监听。浏览器和终端应在同一台电脑；远程环境需自行配置回环转发。

独立授权库位于 `data/providers/oura/auth.sqlite3`，Secret 与令牌使用系统 keyring 密钥加密；每个 Account 独立关联。新绑定会话默认使用 Cloud 授权（`legacy`），复用已保存应用时也如此。应用确需新版服务器时，显式使用 `oura bind --oauth-server modern`。会话固定 Token 交换与刷新端点。回调携带 issuer 时使用精确白名单：Cloud 入口接受 Oura modern issuer 和历史 Cloud 值，显式 modern 仅接受 modern issuer。Cloud 可跳转新版授权服务，不因此改选 Token 端点。modern 和 legacy 绑定均不发送 `scope` 参数，由用户在 Oura 页面选择权限；`--items` 仅筛选同步项目，绑定入口不再接受该参数。绑定操作本身不执行健康同步；已有授权范围保持不变，需显式重新绑定才能调整。`OAUTH_SCOPE_INVALID` 表示平台拒绝了请求的权限，应核对应用权限配置及所选授权服务器后重试，程序不会自动补入固定 scope，与用户主动拒绝区分。`OAUTH_TOKEN_CLIENT_INVALID` / `OAUTH_TOKEN_UNAUTHORIZED` 表示令牌交换阶段的客户端认证失败，应核对 Client ID 与 Secret；`OAUTH_IDENTITY_UNAUTHORIZED` 表示令牌保存后身份查询被拒绝。浏览器带回 code 不代表令牌交换已成功。`oura status --account OWNER_ID` 查看安全元信息；令牌已保存但身份查询或核心提交失败时，用原调用者运行 `oura recover --account OWNER_ID`。未保存或已过期的令牌需要重新授权。重新授权保留原连接，不自动换绑。健康同步会在 Link 内刷新过期令牌，一次性刷新结果不确定时要求重新授权。尚未实现应用 Secret 轮换、断开或授权删除；清理健康数据不代表撤销 Oura 授权。见[绑定与数据库说明](docs/oura-api/binding.md)。

## 同步 Oura 数据

明确授权读取所选健康数据后，在自己的终端执行；现有仅身份授权需重新绑定，并在 Oura 页面自主选择所需权限：

```sh
.venv/bin/health-weave oura bind
.venv/bin/health-weave oura sync --mode range --start 2026-11-01 --end 2026-11-30 --items daily_activity,sleep,heartrate
.venv/bin/health-weave oura sync --mode full --start 2020-01-01 --items daily_activity,sleep,heartrate
.venv/bin/health-weave oura sync --mode incremental --items daily_activity,sleep,heartrate --overlap-days 7
```

`oura sync` 默认输出便于阅读的文本：请求进度写入 stderr，最终资源表格写入 stdout。每次数据请求显示资源、逻辑窗口、页码、尝试次数、下载状态、大小及耗时；落库后显示收到记录数与新增渠道版本数，重试和窗口拆分也有提示。采集与整合分别显示状态，收到条数可能包含接口重叠返回。`oura sync --json` 保留结构化结果并关闭进度。支持颜色的终端使用前景/背景色突出状态；重定向、`NO_COLOR` 或 `TERM=dumb` 使用纯文本。Ctrl-C 返回 130，保留已提交页。本次显示改进不调整源接口的日期窗口边界。

CLI 同步日期结束值包含当日，公共 Python 范围和日期查询结束值排除当日；时间戳结束值排除该时刻且必须带偏移。`full` 必须提供明确历史开始；`incremental` 要求每个范围项目已有采集基线，默认回看 7 天。省略 `--items` 选择全部 19 个资源，`sources` 可查看项目名称。设备/个人资料快照不声称历史覆盖。`--timezone` 指定日期转换为采样边界的时区，默认 UTC。

资源、时间片和游标页严格串行。每页先归档原始字节，完整写入私有 Oura 模型，再映射到强类型统一实体。映射失败保留渠道数据，可用 `recover` 离线恢复。结果区分 `collected_through`、`integrated_through`、待处理数量及逐项目错误；部分或失败返回非零退出码。[映射清单](docs/oura-api/mapping.md)说明仅保留在渠道的字段及映射工作预算。

协助家人时，在命令前使用 `--actor ACTOR_ID`，在 `sync` 后使用 `--account OWNER_ID`；Oura 同步的 `--account ACCOUNT_ID` 选择该 Account 关联的 Oura；省略、空字符串或不带值时选择已配置默认 Account，独立于 `--actor`。显式 `--account self` 仍指调用者。省略调用者时使用已配置默认账户，同步不会新建账户；缺少默认账户或目标未关联 Oura 时明确报错。通用 `sync --source oura` 支持相同的同步选择参数，仍输出 JSON。`query --entity sleep_episode` 或 Python `ops.health.query(...)` 读取统一健康实体；`ops.devices.query(...)` 独立查询设备。模型保留测量方法与上下文，SDNN、RMSSD 和方法未知的 HRV 分开，不混合不同平台评分。使用 `apple-health serve --token-file PATH` 接收配对客户端上传的 Apple Health 数据。

用 `query --entity heart_rate` 查询 Oura 心率点和睡眠窗口统计。主睡眠提供最低心率时，还可用 `query --entity heart_rate_estimate` 查询静息估计。步数演示请使用新目录，旧版 BPM 观测与序列没有转换层。

验证使用合成平台与临时存储；真实 Oura 分页、授权和 Token 轮换仍需单独授权联调。本轮不更新消费 SKILL 说明或打包产物。


## 命令与运行数据

全局参数放在子命令前：

```sh
.venv/bin/health-weave --help
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" sources
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID accounts list
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID query --account OWNER_ID
```

`Account` 是唯一系统账户模型。`actor_account_id` 表示发起账户，`account_id` 表示数据 Owner。家庭成员可以相互维护数据，`self` 始终指发起账户。普通健康操作需要有效发起账户；只有首次创建账户可省略。其他命令包括 `connect`、`sync`、`recover`、`explain`、`analyze` 和 `purge`，参数见各命令的 `--help`。

导出私有的中文离线健康日志，可运行 `health-weave --actor CALLER_ID dashboard --account OWNER_ID --timezone Asia/Shanghai`。属主默认为调用者，时区默认为本机当地时间。在启用 JavaScript 的浏览器中打开返回的 HTML 文件，同步后重新运行即可刷新。请妥善保管含健康数据的文件。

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

适配器和应用分别在自己的 `plugins.py` 中装配普通 Python 组件。Engine 接收适配器实例，不加载插件或执行分析器。API 和 Skill 是受信任的进程内 Python 入口，Oura 绑定使用临时本地回调服务；版本化 Agent Skill 携带应用安装包，可独立安装。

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
- [工程入口](AGENTS-zh.md)、[任务指南](docs/agent-guides/README.md)及[文档索引](docs/README.md)。
- [Oura 规范说明](docs/oura-api/README.md)与 [WHOOP 规范说明](docs/whoop-api/README.md)。

测试使用合成数据和临时目录。真实平台授权及同步需单独取得用户授权，并进行对应平台验证。

## 重置本地测试环境

开发辅助脚本 [tests/reset_runtime.py](tests/reset_runtime.py) 通过参数显式选择清理项，默认仅预览：

```sh
.venv/bin/python tests/reset_runtime.py --unified-data
.venv/bin/python tests/reset_runtime.py --oura-data --unified-data
.venv/bin/python tests/reset_runtime.py --oura-data --unified-data --oura-auth --outputs
.venv/bin/python tests/reset_runtime.py --oura-auth
.venv/bin/python tests/reset_runtime.py --oura-auth --apply
.venv/bin/python tests/reset_runtime.py --oura-auth --outputs --apply
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all --apply
```

省略 `--runtime-dir` 时使用 `~/.health-weave/record/`，清理范围为该运行目录中的所有 Account。执行前停止客户端和 OAuth 回调进程。`--oura-data` 清理 Oura 渠道库、原始归档和同步任务，保留账户及授权；已有统一引用时须组合 `--unified-data`。`--unified-data` 清理所有来源的统一数据、投影、回执和任务，保留渠道原始数据，并重置 Oura 确认标记以便离线 recover 重建；账户、默认选择、连接和策略保留。`--oura-auth` 额外删除 Oura 应用凭据、授权和连接；存在渠道/归档时须组合 `--oura-data`。`--outputs` 清理已登记的内部产物目录。选择性参数可组合并按依赖顺序执行；`--all` 必须单独使用。详见[清理参数与恢复说明](tests/README.md#reset-a-disposable-local-test-runtime)。

`--all` 清理运行数据、已登记的内部输出目录和 `apps/`，包括所有 Account；保留 writer.lock 文件，避免并发进程使用不同锁文件，下一次初始化时没有账户。无关的根目录文件、外部输出目录、系统 keyring 密钥和平台授权不变。预览会列出保留的外部输出位置；索引损坏时给出提示，无法识别的位置不清理。源码、虚拟环境、家目录等危险根路径会被拒绝，不沿符号链接删除其他目录。清理中途失败时，排除原因后可重复执行。此脚本是仓库测试工具，不是消费 Skill 命令，也不撤销远端平台授权。

后续增加清理参数时，在 `TARGETS` 中添加带预览与执行函数的 `CleanupTarget`，并在 [tests/test_reset_runtime.py](tests/test_reset_runtime.py) 验证受影响和必须保留的状态。脚本不进入应用 wheel 或消费 Skill 安装包。

## Agent Skill 打包

使用项目环境构建消费数据的 Skill：

```sh
.venv/bin/python ops/skills/build.py
```

生成 `dist/health-weave-<version>.skill.zip`，它是 ZIP 归档，包含 `health-weave/` Skill 目录、应用 wheel 和安装助手。将目录解压到 Agent 的 Skill 位置；Agent 按照 `SKILL.md`，在该目录运行 `python3 scripts/install.py` 即可安装，无需源码仓库。安装复用一个 `~/.health-weave/runtime/` 环境，并下载 Python 依赖；记录默认保存在 `~/.health-weave/record/`。

使用说明维护在 `ops/skills/SKILL.md.template` 中；构建时生成 `SKILL.md`，应用与 Skill 版本统一读取 `pyproject.toml`。模板随实际能力同步维护。当前包支持合成来源、同步、查询、报告及个性化数据消费脚本，已支持 Oura 交互授权与 CLI 健康同步；WHOOP 授权尚未实现。构建产物由 Git 忽略。

明确获得用户授权后，可运行 `oura diagnose-application --client-id CLIENT_ID`：用已保存凭据分别发起一次表单认证与一次 Basic 认证请求，授权码为合成无效值，不重用用户回调 code；只返回安全状态和错误码，不保存令牌。普通绑定不会自动执行此诊断。
