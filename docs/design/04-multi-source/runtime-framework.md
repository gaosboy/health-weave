# 第一轮运行时框架

日期：2026-11-26。版本：`health-app 0.1.0`，Language 扩展契约 `1`，SQLite schema `1`。

本文记录已实现范围；完整目标仍以[架构设计](multi-source-architecture.md)和[统一模型](unified-health-model.md)为准。本轮使用合成来源验证运行链，不访问 Oura/WHOOP，也不迁移归档应用的数据或配置。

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

Language 类型在 `health_app/language/`，Engine 编排在 `engine/service.py`、`engine/sync.py`，核心 schema 在 `engine/storage/schema.py`。适配器和应用各自通过 `plugins.py` 装配，`bootstrap.py` 组装实例，Engine 不导入 applications 或插件加载器。

| 扩展位置 | 本轮组件 | 验证作用 |
| --- | --- | --- |
| Adapter-link | `DemoLink`，来源 `demo` / `demo-secondary` | 两个独立绑定存储、合成采集和归档、映射公共观测 |
| Adapter-merge | `ObservationMerge` | 同 Owner、指标/单位/方法/时间相同才分组；按来源优先级选值 |
| Applications / Analyzer | `SummaryAnalyzer` | 通过公共查询的固定快照计算静息心率数量、均值、最小与最大值 |
| Applications / Reports | `HtmlReport` | 自包含 HTML，保存输入修订与组件版本 |

## 安装与公共操作

安装和演示见[根 README](../../../README.md)。运行根目录默认 `~/.local/share/health-app/`；源码包内不能作为运行或输出路径。当前文件锁依赖 `fcntl`，适用于 macOS/Linux。

以下脚本可在已安装环境执行，运行目录只保存合成数据：

```python
from health_app.bootstrap import bootstrap
from health_app.language.policies import IntegrationPolicy
from health_app.applications.commands import run_analysis

runtime = bootstrap('/tmp/health-app-python-example', demo_keys=True)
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
from health_app.applications.api import handle
from health_app.applications.skill import run

request = {'operation': 'health.query', 'params': {'account_id': mom.account_id}}
assert handle(ops, runtime.paths, request) == run(ops, runtime.paths, request)
```

白名单操作见 `applications/commands.py`，包括 `analysis.run` 和 `integration.rebuild`。不通过任意对象反射分发。`ok` 表示调用是否返回，任务另有 `succeeded` / `partial` / `failed` 状态和安全错误代码；不输出原始异常或平台载荷。

## 扩展组件

组件是受信任的普通 Python 对象，声明 `contract_version='1'`、组件身份和非空 `version`，实现 Language Protocol。两端装配时检查契约版本、重复身份与所需方法；修改启用集合后重新组装/重启，无自动安装、热加载或全局注册中心。

适配器侧通过 `bootstrap(link_factories=..., merge_factories=...)` 注入工厂；Link 工厂接收运行路径和归档端口，Merge 工厂不接收平台或存储对象：

```python
from health_app.adapters.link.demo import DemoLink
from health_app.adapters.merge.observation import ObservationMerge

runtime = bootstrap('/tmp/health-app-adapter-example', demo_keys=True,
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
- 策略重算保留分组对应实体 ID。重建来源头必须匹配已提交内容哈希；缺证据、密钥或兼容 mapper 则失败并保留原结果。改变映射语义的升级需要后续显式迁移流程，本轮不自动重解释旧事实。
- 观测为单值实体，血缘记录所有候选及选中来源、证据哈希、来源修订、mapper/Merge/策略版本和选源理由；本轮没有数值单位转换，恒等映射以 Observation 单位/方法和 mapper 版本解释。
- 分析绑定一次查询的数据/覆盖修订。报告按 Owner 保存 `report.html` 与 `manifest.json`；临时目录整体发布，发布时持锁复查修订。缓存核验元信息和内容哈希；输入变化期间拒绝发布，无上传或自动分享。
- `data.purge_connection` 先阻止连接继续采集/重放，删除其来源头和批次回执、重整合剩余来源，并清除引用该连接的撤下记录、该连接归档及已登记输出位置中目标 Owner 的全部 output；文件清理失败由恢复继续。其他 Owner 不受影响；保留最小连接抑制记录防止旧来源重新绑定。

`data/output-roots.json` 记录本运行根目录曾使用的输出位置，更改 `--output-dir` 并重启后，清理仍覆盖已登记位置；不要手工丢弃该索引。用户另行复制的文件不属于登记产物。

默认密钥端口为系统 keyring；测试用替身，不接触机器真实凭据。演示文件密钥与归档同盘，只验证流程，不提供独立密钥保护。密文归档、数据库、报告文件限制本地权限；核心库和报告本身不加密。

## 本轮边界与后续工作

本轮只落地 `Observation` 的静息心率及步数标量类型，示例采集/分析使用静息心率；没有睡眠、训练、评分或 HealthProfile 的实现。账户只支持创建/列表，没有修改、停用和整个账户删除。

Oura/WHOOP OAuth、真实分页和增量水位、Webhook、调度与自动重试预算、映射升级 dry-run、历史隔离重放、容量/保留政策、范围删除、凭据撤销和密钥销毁、SQLite 迁移及跨版本升级均未实现。连接 purge 保留合成平台绑定记录及密钥，不代表完整平台断开或全部物理擦除；SQLite 页、备份和另行复制报告不在其清理保证内。

第一轮数据规模小，映射及纯 Merge 在文件锁保护下执行，重建/提交中部分候选计算仍在数据库事务内；后续接真实批量来源时，将计算移到写事务外并校验基准修订，缩短数据库写锁时间。当前没有健康查询分页，coverage 仅提供合成任务窗口、状态及待应用批次数，不声称来源完整覆盖或无数据证明。

CLI 为 JSON 命令行入口，不含旧版浏览器授权交互；API 没有 HTTP 服务，Skill 没有独立分发包。首期受信任本地选择账户、家庭共享，不能作为远程身份认证方案。Windows、Python 版本矩阵与系统 keyring 的真实平台联调留待后续。

本轮验收以 `python -m unittest discover -s tests`、独立虚拟环境安装及 CLI 演示为准。测试使用临时合成数据，不读取原项目私人运行状态；具体执行结果记录在[本轮计划](../../superpowers/plans/2026-11-26-runtime-framework.md)。
