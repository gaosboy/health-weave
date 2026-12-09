# 运行能力与公共操作

版本：`health-weave 0.1.3`，Language 扩展契约 `1`，SQLite schema `1`。

本文描述已实现能力；目标设计见[架构](architecture.md)和[统一模型](health-model.md)。健康同步使用合成来源；Oura 可通过显式交互命令授权绑定，WHOOP 未实现。

## 运行流程与源码入口

```mermaid
flowchart LR
    CLI[CLI / Python API / Skill] --> OPS[ToolChain]
    OPS --> E[Engine]
    E --> L[Demo Link]
    L --> A[加密归档]
    L --> C[统一 Candidate]
    C --> E
    E --> M[Observation Merge]
    M --> E
    E --> DB[SQLite 活数据 / 血缘 / 回执]
    OPS --> Q[固定查询快照]
    Q --> AN[Summary Analyzer]
    AN --> R[HTML Renderer]
    R --> O[output / Owner / reports]
```

Language 类型在 `core/language/`，Engine 编排在 `engine/service.py`、`engine/sync.py`，核心 schema 在 `engine/storage/schema.py`。适配器和应用各自通过 `plugins.py` 装配，`bootstrap.py` 组装实例，Engine 不导入 applications 或插件加载器。

| 扩展位置 | 当前组件 | 验证作用 |
| --- | --- | --- |
| Adapter-link | `DemoLink`，来源 `demo` / `demo-secondary` | 两个独立绑定存储、合成采集和归档、映射公共观测 |
| Adapter-merge | `ObservationMerge` | 同 Owner、指标/单位/方法/时间相同才分组；按来源优先级选值 |
| Applications / Analyzer | `SummaryAnalyzer` | 通过公共查询的固定快照计算静息心率数量、均值、最小与最大值 |
| Applications / Reports | `HtmlReport` | 自包含 HTML，保存输入修订与组件版本 |

## 安装与公共操作

安装和演示见[根 README](../../README.md)。运行根目录默认 `~/.health-weave/record/`；源码包内不能作为运行或输出路径。当前文件锁依赖 `fcntl`，适用于 macOS/Linux。

以下脚本可在已安装环境执行，运行目录只保存合成数据：

```python
from core.bootstrap import bootstrap
from core.language.policies import IntegrationPolicy
from core.applications.commands import run_analysis

runtime = bootstrap('/tmp/health-weave-python-example', demo_keys=True)
dad = runtime.operations().accounts.create('Dad')  # 仅第一个账户可匿名创建
ops = runtime.operations(dad.account_id)
mom = ops.accounts.create('Mom')
connection = ops.connections.connect('demo', account_id=mom.account_id)
window = dict(start='2026-01-01T00:00:00Z', end='2026-01-04T00:00:00Z')
sync = ops.sync.run(account_id=mom.account_id, connection_id=connection.connection_id, **window)
assert sync['status'] == 'succeeded'
snapshot = ops.health.query(account_id=mom.account_id, **window)
assert [record.payload.value for record in snapshot.records] == [60, 70, 80]
assert ops.health.query(account_id='self').records == ()  # self 仍为 Dad
explanation = ops.health.explain(snapshot.records[0].entity_id, account_id=mom.account_id)
report = run_analysis(ops, runtime.paths, account_id=mom.account_id, **window)

secondary = ops.connections.connect('demo-secondary', account_id=mom.account_id)
ops.sync.run(account_id=mom.account_id, connection_id=secondary.connection_id, **window)
ops.integration.rebuild(account_id=mom.account_id,
    policy=IntegrationPolicy(sources=('demo-secondary', 'demo'), version=2))
# 同一实体 ID 的值变为 65、75、85；data_revision 改变，旧分析缓存失效。
```

此创建账户示例需要空运行目录；重启后保留已有账户 ID，通过 `runtime.operations(actor_account_id)` 继续操作。CLI `demo` 自动保存并复用演示 ID。

ToolChain 还提供 `accounts.list`、`connections.list`、`sources()`、`job(operation_id)`、`sync.recover` 和 `data.purge_connection`。范围同步只支持 `mode='range'`，要求带时区的 `[start,end)`；单来源例子每个 UTC 零点生成一条固定观测，最大窗口 31 天。查询同样按观测开始时间筛选。多连接时显式指定连接或 `source='all'`，所有连接仍限定同一 Owner。

API 与 Skill 是受信任本地 Python 入口，使用同一个请求对象和 JSON 兼容返回值：

```python
from core.applications.api import handle
from core.applications.skill import run

request = {'operation': 'health.query', 'params': {'account_id': mom.account_id}}
assert handle(ops, runtime.paths, request) == run(ops, runtime.paths, request)
```

白名单操作见 `applications/commands.py`，包括 `analysis.run` 和 `integration.rebuild`。不通过任意对象反射分发。`ok` 表示调用是否返回，任务另有 `succeeded` / `partial` / `failed` 状态和安全错误代码；不输出原始异常或平台载荷。

## 扩展组件

组件是受信任的普通 Python 对象，声明 `contract_version='1'`、组件身份和非空 `version`，实现 Language Protocol。两端装配时检查契约版本、重复身份与所需方法；修改启用集合后重新组装/重启，无自动安装、热加载或全局注册中心。

适配器侧通过 `bootstrap(link_factories=..., merge_factories=...)` 注入工厂；Link 工厂接收运行路径和归档端口，Merge 工厂不接收平台或存储对象：

```python
from core.adapters.link.demo import DemoLink
from core.adapters.merge.observation import ObservationMerge

runtime = bootstrap('/tmp/health-weave-adapter-example', demo_keys=True,
    link_factories=(DemoLink,),
    merge_factories={'observation': ObservationMerge})
```

应用侧使用 `load_applications(analyzer_factories=..., renderer_factories=...)`，将返回值传入 `run_analysis(..., components=...)`；默认装配清单位于 `applications/plugins.py`。分析器获得固定查询上下文，不能通过此端口改变 Owner 或窗口；输出元信息须与输入账户和修订一致。组件是受信任代码，此接口不构成 Python 沙箱。

新增真实 Link 必须自己维护平台账号与授权，先归档再返回 `ArchivedBatch`，将来源内容映射为 `Candidate`；不得让应用消费平台响应或让 Merge 调用 Link。演示文件密钥只允许内置合成来源，新真实来源需使用系统密钥库。

## 持久化、恢复及产物

- 归档保存原始响应字节及 Owner/连接/抓取时间/内容哈希，加密后原子写入。新来源修订和删除证据保持独立；相同事实重复抓取保留新获取证据，但不改变健康实体修订。
- 核心库只保存账户、连接索引、来源有效头、活数据及血缘、策略、任务和批次回执，不建平台健康镜像库。来源头与活数据、血缘、批次应用回执同事务提交；写操作按运行根目录文件锁串行。
- 映射/提交失败保留证据，不推进该批次有效头；恢复扫描补登记已归档但未登记批次。已应用回执直接跳过，不再调用 mapper；一个坏批次不阻塞其他独立批次。崩溃遗留运行任务标记为 `INTERRUPTED`，另起恢复任务保留新发起账户记录。
- 更新按来源修订执行；同修订不同内容明确冲突，迟到旧修订不会覆盖新值或删除标记。普通空批次不代表删除。每次 Merge 使用已提交来源头加本批变更，防止只整合最新一页。
- 策略重算保留分组对应实体 ID。重建来源头必须匹配已提交内容哈希；缺证据、密钥或兼容 mapper 则失败并保留原结果。改变映射语义的升级需要后续显式迁移流程，当前不自动重解释旧事实。
- 观测为单值实体，血缘记录所有候选及选中来源、证据哈希、来源修订、mapper/Merge/策略版本和选源理由；当前没有数值单位转换，恒等映射以 Observation 单位/方法和 mapper 版本解释。
- 分析绑定一次查询的数据/覆盖修订。报告按 Owner 保存 `report.html` 与 `manifest.json`；临时目录整体发布，发布时持锁复查修订。缓存核验元信息和内容哈希；输入变化期间拒绝发布，无上传或自动分享。
- `data.purge_connection` 先阻止连接继续采集/重放，删除其来源头和批次回执、重整合剩余来源，并清除引用该连接的撤下记录、该连接归档及已登记输出位置中目标 Owner 的全部 output；文件清理失败由恢复继续。其他 Owner 不受影响；保留最小连接抑制记录防止旧来源重新绑定。

`data/output-roots.json` 记录本运行根目录曾使用的输出位置，更改 `--output-dir` 并重启后，清理仍覆盖已登记位置；不要手工丢弃该索引。用户另行复制的文件不属于登记产物。

默认密钥端口为系统 keyring；测试用替身，不接触机器真实凭据。演示文件密钥与归档同盘，只验证流程，不提供独立密钥保护。密文归档、数据库、报告文件限制本地权限；核心库和报告本身不加密。

## 当前限制

当前只实现 `Observation` 的静息心率及步数标量类型，示例采集/分析使用静息心率；没有睡眠、训练、评分或 HealthProfile 的实现。账户只支持创建/列表，没有修改、停用和整个账户删除。

Oura 健康同步、WHOOP OAuth、真实分页和增量水位、Webhook、调度与自动重试预算、映射升级 dry-run、历史隔离重放、容量/保留政策、范围删除、凭据撤销和密钥销毁、SQLite 迁移及跨版本升级均未实现。连接 purge 保留合成平台绑定记录及密钥，不代表完整平台断开或全部物理擦除；SQLite 页、备份和另行复制报告不在其清理保证内。

合成数据规模小，映射及纯 Merge 在文件锁保护下执行，重建/提交中部分候选计算仍在数据库事务内；后续接真实批量来源时，将计算移到写事务外并校验基准修订，缩短数据库写锁时间。当前没有健康查询分页，coverage 仅提供合成任务窗口、状态及待应用批次数，不声称来源完整覆盖或无数据证明。

CLI 为 JSON 命令行入口；API 没有常驻 HTTP 服务，Oura 授权使用临时回环回调服务，Agent Skill 由 `ops/skills/` 打包，携带应用 wheel 和使用说明。首期受信任本地选择账户、家庭共享，不能作为远程身份认证方案。Windows、Python 版本矩阵与系统 keyring 的真实平台联调留待后续。

验证使用 `.venv/bin/python -m unittest discover -s tests`、安装检查及 CLI 演示。所有测试使用临时目录和合成数据。

## Oura 交互绑定

`health-weave oura bind` 在用户控制的本地交互终端运行。空运行目录首次创建主用户默认 Account；既有目录无默认时需要选择。默认只用于 Oura 命令的调用者选择，其他 CLI/API 仍显式选择 actor。Owner 独立指定，`self` 不改变含义。`bootstrap()` 不创建账户。

Oura Link 组件版本 `1`，独立授权库 schema `1`，API `v2`，尚无健康 mapper。每个 Account 最多绑定一个 Oura 用户，每个 Oura 用户只能归属一个 Account；多个家庭账户的授权独立保留。授权使用随机 state 与 S256 PKCE，申请 `personal`，只保留 personal_info 的稳定 ID。Token 响应未返回 scope 时授权范围记为未知，不依赖已弃用的回调 scope。

Engine 通过可选 AuthorizationAdapter 能力调用 Link，经 `ops.authorization.applications/prepare/complete/status/recover/cancel` 暴露公共操作。Secret 仅由用户在终端隐藏输入后经公共操作传给 Link，不在通用 JSON 请求分发中开放凭据操作。授权信息和协议均留在 Link 内部。核心库增加兼容的 `account_defaults` 表，保留 schema `1`；旧目录不自动猜测主用户。

临时回调默认 `http://localhost:8765/oura/callback`，只监听 IPv4 回环。开启监听后倒计时 5 秒打开浏览器，最多等待 600 秒；成功后页面倒计时 3 秒尝试关闭，服务倒计时 5 秒关闭；拒绝、取消和失败也关闭。平台登记是否接受该本地回调仍需真实注册联调。`oura guide` 导出随 wheel 携带的中英文离线 HTML 指引、共用样式和四张截图；默认打开英文，`--language zh` 打开中文。源文件统一位于根目录 `resources/`，两种页面可通过链接切换。

授权库加密保存 Secret、Token、PKCE verifier，系统 keyring 使用 `health-weave` 服务及运行目录命名空间。授权码不保存。先保存令牌，再获取平台 ID、暂存绑定、提交核心连接、确认私有绑定；`oura recover --account OWNER_ID` 使用原 actor 恢复已保存令牌和未确认绑定。令牌交换中断但未保存时需重新授权；本轮不实现自动刷新、Secret 轮换、撤销或完整授权删除。健康 purge 不删除授权，不应解释为解绑。详情见 [Oura 绑定说明](../oura-api/binding.md)。

2026-12-08 已修正新平台注册应用与旧授权服务器不兼容的问题：新应用默认 modern（moi 授权/Token 配对），支持 `oura bind --oauth-server legacy`。服务器按会话保存，已有会话以 legacy 兼容迁移；回调含 `iss` 时在接收和 Link 两处核对。旧 cloud 入口 400、新 moi 入口到登录页 302 的比较仅用了非敏感 Client ID 和回调地址，未交换真实 Token。

交互参考 OuraApp：复用加密应用凭据、三步提示、TTY 颜色与 NO_COLOR、每两秒回调等待进度。后台 HTTP 线程不执行平台调用或保存，完全相同的回调可显示已确认结果；不重复消费 code。关闭期间 Ctrl-C 仍释放监听。尚未绑定的应用可修正 Secret，已被保存授权引用的共享 Secret 仍不支持轮换。

0.1.2 进一步按官方 OIDC discovery 修正 scope：modern 请求 `extapi:personal`，legacy 请求 `personal`；每个 session 固定请求的 wire scope。个人资料权限校验兼容两种返回拼写，原始 granted_scopes 不变，未知仍为未知。错误回调按白名单区分 scope 无效、请求无效和主动拒绝；不回显原始错误描述，浏览器显示安全错误码和指导。官方发现响应及差异见 [Oura 资料](../oura-api/README.md)。

0.1.3 增加 Secret 掩码确认（首尾各四字符，短值全隐藏）与 `r` 重新输入；首尾空白规范化，内部空白和控制字符拒绝，确认后才保存。HTTP 失败按 Token/身份阶段区分，并只解析白名单 OAuth error，不回显响应体、描述或请求 URL。`ops.authorization.application_secret_matches` 只返回一致性布尔值；`ops.authorization.diagnose_application` / `oura diagnose-application --client-id CLIENT_ID` 必须显式获用户授权，以合成无效 code 发出两次认证探测，不保存令牌。正常绑定仍使用表单认证，不对同一 code 切换认证方式重试。
