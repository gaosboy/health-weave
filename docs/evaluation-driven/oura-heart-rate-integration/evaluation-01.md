# Oura 心率整合独立评估 01（v1，待用户审阅）

**判定为 PASS。** 单元 `oura-heart-rate-integration`，评估对象为已确认的提交说明 01 v2 对应的唯一候选。独立运行冻结套件 24 例、X01 四例、X02 七十例、X03 九例，合计 107 个测试方法全部通过，无跳过、错误或失败。M01、M02 均通过。本结论仅使用本评估工作树中的独立检查结果。

## 候选和冻结输入

- 候选提交为 `9f75a5266137cc34e4135f2ed4426caaae73d03d`，树为 `1e6cf2bc788b6e1ba91e82b721a0d30111848e62`，直接父提交为基线 `5fb001f5c01ceb3af172adb0490f516a42e8b044`。
- Git 显示 detached HEAD。工作区及暂存区相对 HEAD 均无跟踪差异。逐项读取 git ls-tree -rz HEAD 的 185 个条目，以实际文件字节、Git blob 头及 SHA-1 重算对象 ID，同时比较文件类型和可执行位，185 项全部一致。唯一未跟踪文件是评估方冻结测试。相对基线共 38 个文件，增加 226 行、删除 119 行，git diff --check 无错误。
- 运行环境为既有项目虚拟环境 Python 3.15.2。命令与套件入口分别核验 core 导入位置为下述工作树的 core/__init__.py。按本次确认执行 X03 九例、类型化估计引用、版本升级、步数汇总和无效输入拒绝。

| 资产 | 版本 | 实测 SHA-256 |
|---|---|---|
| [request.md](request.md) | v1 | `5afe69971819029beab885fb0ead8cf9be1f8047ccf3c356ae94dc3195158f0f` |
| [plan.md](plan.md) | v1 | `1e23fd3d16f83763c6d6872cc80327e2b7adc7636a2634404ceced0e7158c69d` |
| [unit-spec.md](unit-spec.md) | v1 | `59e4343b9b376a2d32804bfbb1c3341abe92edfbc73a6b10e756499ef00ad052` |
| [evaluation-contract-v1.md](evaluation-contract-v1.md) | v1 | `529fa33ad7161cb74384df84798ee2d30946dea96359e0975100779c9a2245e0` |
| [evaluation-cases-v1.md](evaluation-cases-v1.md) | v1 | `ca6881e542e1fc4ba2ad39036bc79f65c63dbb2dc776d8123cb97bc8d0bfc694` |
| [submission-01.md](submission-01.md) | 01 v2 | `032b9aaf23ab5012749ab09524267a560b1619e159d7d760d0fe6c3f4ad820f2` |
| tests/evaluation/oura_heart_rate_integration/test_contract.py | v1 | `b9102861f24806e4766d6ae788f33618e9ea43635c270b57194ab54c382505d7` |

全部摘要与确认值一致。独立测试运行后复核文件摘要未变。

## 复现命令

在评估工作树中执行。测试组均返回 0。X02 循环按表列顺序执行五条发现命令。

```bash
D=/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/oura-heart-rate-integration
cd "$D/.local/worktrees/oura-heart-rate-integration/evaluation"
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
S=tests/evaluation/oura_heart_rate_integration
BASE=5fb001f5c01ceb3af172adb0490f516a42e8b044
export PYTHONDONTWRITEBYTECODE=1
git status -sb -uall
git rev-parse HEAD HEAD^{tree} HEAD^
git diff --exit-code HEAD
git diff --stat
git diff --cached --stat
git ls-files -v
shasum -a 256 "$D"/{request,plan,unit-spec,evaluation-contract-v1,evaluation-cases-v1,submission-01}.md "$S/test_contract.py"
"$P" -V
"$P" -c 'from pathlib import Path; import core; assert Path(core.__file__).resolve()==Path("core/__init__.py").resolve(); print(core.__file__)'
"$P" -m unittest discover -s "$S" -v
"$P" -m unittest discover -s tests -p test_reset_runtime.py -k test_unified_reset_preserves -k test_active_sync_lease -k test_failed_core_clear -k test_busy_writer -v
for name in language oura_mapping oura_sync applications dashboard_export; do
  "$P" -m unittest discover -s tests -p "test_$name.py"
done
"$P" -m unittest discover -s tests/evaluation/dashboard -v
git diff --check "$BASE" HEAD
git diff --name-status "$BASE" HEAD
git diff --shortstat "$BASE" HEAD
git diff "$BASE" HEAD -- core resources tests README.md README-zh.md docs/agent-guides docs/design docs/glossary.md docs/oura-api docs/superpowers
git diff "$BASE" HEAD -- ops
git diff "$BASE" HEAD -- docs/evaluation-driven docs/oura-api/openapi.json
git grep -niE 'single.source|one (channel|source)|only one|stay separate|单一来源|单源|一条.*来源|一条渠道|合并|填补' -- AGENTS.md AGENTS-zh.md docs/agent-guides docs/design docs/glossary.md docs/superpowers/*/*channel-integrat*
git grep -niE 'heart.?rate|bpm|心率|step_count' -- README.md README-zh.md core resources tests docs/agent-guides docs/design docs/glossary.md docs/oura-api/mapping.md docs/oura-api/runtime.md
git status --short -uall
```

## 冻结用例逐项证据

独立套件用时 2.105 秒。以下数据均为合成夹具结果。表中 ID 与冻结用例的测试方法一一对应。

| ID | 结果 | 实测证据 |
|---|---|---|
| R01 | 通过 | awake、workout、rest、sleep、live、session 各仅一条零值 point，保留时刻、来源场景和路径，无结束时间或附加估计 |
| R02 | 通过 | sleep 与 session 原位 0、2 相差 61 秒，修订为 1、2、3 后仅索引 2 复用键。空数组和全空数组仅有父事件 |
| R03 | 通过 | 七组双项、单项、零值、显式空和缺失输入均保留 84 点。仅有已知统计时写一个闭合窗口，均值与最低值状态独立。最低零产生静息零 |
| R04 | 通过 | 四种睡眠类型中仅 long_sleep 产生 resting 48。类型化 assessment_of 和 derived_from 分别指向对应事件和统计，无推断回看天数 |
| R05 | 通过 | 两种事件拒绝零、负、布尔、空和字符串间距。负值、均值低于最低值、零长统计窗口均被拒绝 |
| R06 | 通过 | 两层 readiness 的缺失、null、0、87 与原生 Score 及字段状态一致，无生理测量输出 |
| R07 | 通过 | 两种旧指标注册均消失，两类 Observation 和 SignalSeries 拒绝合法数值的旧 bpm 请求，两类零步有效 |
| R08 | 通过 | 两类 HRV 序列保留 0、空、30 ms，平均 HRV 34 ms，运动分类及 motion_count 保留 |
| R09 | 通过 | 三类来源整合器、规则、来源模型版本均为 2，新心率子键未沿用旧异型身份 |
| B01 | 通过 | 三组固定投影数 1、3、4 的边界输入分别得到 4096 个唯一键，包含空位、零值、两个 HRV 块 |
| B02 | 通过 | 三组 4097 投影和 32769 空位均触发 MAPPING_BUDGET，未进入被拦截的 Projection、HeartRate 或 SignalSample 构造 |
| P01 | 通过 | OuraLink 使用授权和传输替身。公开查询共 14 条，含 10 点、1 统计、1 估计、2 父事件。旧载体与待办均为零。解释、关联、渠道修订、归档引用及哈希相符 |
| P02 | 通过 | 另一账户 self 无数据，越范围解释及关联两端均返回 RECORD_NOT_FOUND。显式目标可查一条统计 |
| P03 | 通过 | 初始 10 条，空页和重复同步无丢失，重启检查 2、应用 0。修改后目标余 4 条，原索引 2 保留 ID，修订加一，75 位于 80 秒。删除后目标历史 6 条均失活，另一事件及重放结果不变 |
| P04 | 通过 | 已成功写入后送入超限修订，采集成功、整合 pending、整体 partial，阶段 integration 报 MAPPING_BUDGET。完整新修订留待办，旧快照和唯一回执保留，离线重试仍未误确认 |
| P05 | 通过 | 注入整合超时后统一输出为空、待办 1。重启离线应用 1，待办清零且有一条估计 |
| P06 | 通过 | 确认写入中断时已有可读统一结果和 1 条待办。重试应用 0，待办清零，快照不变 |
| P07 | 通过 | 同页正常睡眠成功，零间距事件独自待办，离线重试仍为 partial，正常事件未改变 |
| T01 | 通过 | 仅在 TemporaryDirectory 内预览、应用 --unified-data。预览无变更，应用后统一记录、核心头、回执、任务为零，连接、渠道修订及密文、归档不变。全部重新待办，离线重建负载一致后清零 |
| A01 | 通过 | 实际仪表板导出得到 0、71.25、63.5、48、48 bpm。点、均值、最低、静息分成四组，两个 48 可区分 |
| A02 | 通过 | CLI demo 与 query 返回三条 step_count/count，分析和 HTML 使用步数，无 bpm，重复执行复用账户 |
| A03 | 通过 | 点、区间单值、双统计、静息和步行估计均可展示，bpm 序列身份可区分。步行只用于验证展示 |
| D01 | 通过 | 双语架构与来源指引、健康模型、词汇表、原设计及计划的八处旧约束文字均已移除 |
| D02 | 通过 | 三类资源的来源清单与映射文档均将相关字段归入 HeartRate，明确主睡眠静息估计 |

## 补充回归

| ID | 结果 | 证据 |
|---|---|---|
| X01 | 4/4 通过 | 0.444 秒。活动租约及忙写锁阻止清理，故障回滚后仍可重放。统一清理保留授权、账户、渠道、策略、归档和输出，支持离线恢复 |
| X02 | 70/70 通过 | language 8、oura_mapping 26、oura_sync 25、applications 8、dashboard_export 3。包含并发租约与进程中断、离线重整合、映射预算及报告发布。相对基线新增零最低值和非法直接采样两例，升级测试改用版本 3 触发重算 |
| X03 | 9/9 通过 | 4.607 秒。A1_inputs、A2_pages、A3_publish、A4_stale、F0_fixture、N1_self_empty、N2_legacy_restart_purge、N3_mixed、N4_signal_latest 全部执行。基线失败的 A2、F0、N3、N4 本次均通过 |

X03 夹具补入两个新实体，原信号夹具改用 HRV。覆盖断言按完整 ENTITY_TYPES 集合核查，分页、重启、失败发布和快照过期检查保留。相对基线 docs/evaluation-driven 和 docs/oura-api/openapi.json 均无差异，历史评估报告和平台快照保持原状。

## 人工核查

**M01 通过。** 对照基线逐段核读命中位置。docs/agent-guides/architecture.md 与 architecture-zh.md 第 27 行保留修订触发、关联、回执、确认顺序和稳定子键。source-integration.md 与 source-integration-zh.md 第 26 行要求保留所有输入证据。docs/design/architecture.md 第 26、208、240 行，health-model.md 第 138、144–151 行和 docs/glossary.md 第 49 行均已删除排他来源规约。docs/superpowers/specs/2026-12-11-channel-integrators-design.md 第 8–16、45–77、93、135、148–152 行和对应 plans/2026-12-11-channel-integrators.md 第 3 行不再禁止跨记录使用证据。保留的一次调用接收一个修订描述触发方式。health-model.md 第 179 行继续隔离不同 Owner，runtime.md 第 42 行限定当前能力。Engine 与 schema 仅修改说明，事务及账户检查未被放宽。双语 README 第 19 行、验证指引第 26 行与消费模板第 18–20 行均已切换步数演示。

**M02 通过。** 对照代码、清单及公开读取结果做了以下复核。

- core/adapters/integration/oura/measurements.py 第 6–13 行和 heart_rate.py 第 9–48 行按来源时刻、原位、正间距构造点，统计按父睡眠边界生成。builder.py 第 227–274、293–312、345–361 行分别核算投影预算、保存来源及父引用、记录统计别名与规则。sleep.py 第 33–45 行及 events.py 第 12–14 行保留 HRV 和运动信号。docs/oura-api/mapping.md 第 7–9、105、116、132–134、159–160、249–254 行与实现相符。
- 另用冻结 Pipeline 的临时夹具和平台替身，输入直接 rest 及两种事件的 [0,null,71.25]，睡眠加双统计。逐条读取 health.explain。直接点保留 /bpm、/source 和原始时刻，两个事件各自保留 23:59:30 +05:30 起点、30 秒间距、/heart_rate/items/0 和 /heart_rate/items/2，父键分别为 sleep:primary、session:primary，upstream_id 与事件相符。统计两端保留 +05:30 与 +01:00，均值与最低值各自指向对应字段。估计输入为 /lowest_heart_rate，公式包含 long_sleep，类型化引用分别指向 sleep:primary 和 sleep:heart_rate:summary。七条心率相关记录的三项版本均为 2。
- core/language/health/entities.py 第 50 行附近和 observation.py 第 25 行不再注册旧 BPM 指标。仪表板保留 resting_heart_rate 词条用于原生贡献项，按新字段、统计及行为展示心率。未发现旧载体的读写转换层。docs/design/health-model.md 第 38–40、65 行和 docs/design/runtime.md 第 17 行一致。
- 独立用 TemporaryDirectory 执行 `"$P" -B -m core --runtime-dir "$TEMP" demo`，再以返回的调用者与目标执行 `"$P" -B -m core --runtime-dir "$TEMP" --actor "$ACTOR" query --account "$OWNER"`。取回步数 60、70、80，按数组重算 count=3、min_steps=60、mean_steps=70、max_steps=80。逐项读取分析结果和 HTML 表格数值，四项均一致。报告位于该临时目录内，无 bpm 文本。

## 范围与交接

只执行冻结契约规定的检查和上述合成复核，未将其他会话的测试或全仓测试结果计入本报告。未访问真实账户、平台、授权、归档或默认运行目录，也未重复执行操作方清理。默认库清理结果由主会话另行核验。通用跨渠道匹配和旧数据迁移不在本次验收范围。未更改跟踪源码或冻结资产，未暂存、提交、合并或发布。报告 v1 交主会话供用户审阅。
