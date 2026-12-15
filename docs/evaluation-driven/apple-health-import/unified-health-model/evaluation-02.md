# unified-health-model · 独立验收 02

**PASS**。冻结 v1 的 18 项必验用例本轮全部通过。[首轮报告](evaluation-01.md) 的 F1 和 F2 均已复验关闭。结论仅适用于提交 `09b1f21db1851d3e8fe4516a98e315edeeab0562`。

## 身份与环境

评价工作树为 `/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/.local/worktrees/unified-health-model/evaluation`。Darwin，共享 Python 3.15.2，core.bootstrap 从该工作树导入。基线 `1d03bfad143821de26ff9412f0edb29d18b82ba4`，父提交 `932bf8f93b304a80a04d15c735881035445f5cbc`，候选树 `ccbb02300683df8a3c8a309fd0e6c9b72ded6c2b`。独立重算以下摘要，均与交接及冻结记录一致。

| 输入 | SHA-256 |
|---|---|
| 相对父提交的完整二进制补丁 | `e5402fdbb268d9836f64746de2128224f1bc10fdba0cc8a56a9cbb16cad6e728` |
| 原始 commit 内容 | `a8531eed2e11e66735d32958784c8155cfdfd25c83bcfa839dd16873c421d4df` |
| [submission-02.md](submission-02.md) | `b4ec8c18abcd8253920956e714160b8a45623631ace054798f5547466a2c0183` |
| [unit-spec.md](unit-spec.md) v3.1 | `e5fbd8b0bf243d6305c7f2d2c28cce60a2cc4f40c3063d61fbaba83afd003acb` |
| [evaluation-contract-v1.md](evaluation-contract-v1.md) v1 | `5caaf72ac8ae80a4336963a8497c0461b8067542e1a1402e2b49e637d37b0337` |
| [evaluation-cases-v1.md](evaluation-cases-v1.md) v1 | `369c1c38c1dc63105cf5520f558ffe7196ee37792bb9ef4967cc483a8e845103` |
| evaluation-01.md | `c2c5f2d15f6c5ea5be8a16727b70a0b26455d884c02171f5f911682d017de987` |
| tests/evaluation/apple_health_model/test_model.py | `18593534d8aea74607a9535e0286f2824cf34d2331e4ceb0abe46c3a4f7dd270` |
| tests/evaluation/apple_health_model/scenarios.py | `4bcc8d3bea913d3219d5b8d368412b77745163f5cc26d0929c58ee4ed21f4ff1` |

## 执行记录

```bash
D=/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/unified-health-model
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
git status --short -uall
git rev-parse HEAD HEAD^{tree} HEAD^
git diff --exit-code HEAD --
git diff --check 1d03bfad HEAD
git diff --check HEAD^ HEAD
git diff --binary --full-index HEAD^ HEAD | shasum -a 256
git cat-file commit HEAD | shasum -a 256
shasum -a 256 "$D"/*.md tests/evaluation/apple_health_model/*.py
grep -E '^[0-9a-f]{64}  tests/' "$D/evaluation-cases-v1.md" | shasum -a 256 -c -
"$P" -V
"$P" -c 'import core.bootstrap; print(core.bootstrap.__file__)'
"$P" -m unittest discover -s tests/evaluation/apple_health_model -v
"$P" -c 'import runpy, sys; suite=runpy.run_path("tests/evaluation/apple_health_model/scenarios.py"); exec(sys.stdin.read()); suite["run"](factory)' <<'PY'
factory=runpy.run_path("tests/test_unified_health.py")["SyntheticChannel"]
PY
tail -36 "$D/evaluation-01.md" | sed -n '/^import runpy$/,/^PY$/p' | sed '$d' | "$P" -
"$P" -m unittest discover -s tests -p test_unified_health.py -v
"$P" -m unittest discover -s tests
"$P" -m pip check
```

直接套件 7/7，冻结序列 P3、S1 均正常返回。专项 9/9，含两项修复回归。全量 298/298，已包含专项，独立套件另跑。依赖检查通过，仅有 pip 缓存权限提示。工作树起止均无跟踪文件差异，仅两份原有冻结脚本未跟踪，结束时再次验证摘要。

独立补测通过上述 Python 标准输入执行，复用 SyntheticChannel 构造合成渠道修订，在临时库运行真实 Engine 和 ToolChain。A 为调用者，B 为显式目标。仅本地规格、合成数据和本地回环回归。使用同一环境的 health-weave，以 --runtime-dir 指向 TemporaryDirectory，调用 demo、--actor A profile --account B 及 --actor A query --entity sleep --account B。

## 首轮问题复验

**F1 已关闭。** 直接执行首轮最小复现，四种输入各自在 query 和 explain 保持原状态。另在同一来源窗口逐次修订，分别输入 unknown、explicit_null、unreadable、not_reported 及未提供状态。每轮同时检查 total_sleep_seconds 和 stage_durations.core。未覆盖时总量为空，未给状态时回落至 not_reported。显式关联 10 分钟 core 后总量为 600，两个有效状态均为 present。重启与离线重整合后仍为 600。撤回阶段并重建，两个字段恢复各自来源状态，总量再次为空。各阶段检查了同一个事件 ID、query 的 provenance 和 explain 的 source_field_states，原始证据均未被推导覆盖。另验证来源报告 0 可直接读取。

**F2 已关闭。** 首轮无父窗、无来源的绝对阶段输入偏移 123，初次读取及重启、重整合、重建后均为 None。独立复测已关联阶段失去来源的修订，旧偏移 600 清空，原窗口成员同步移除。撤窗、重启并离线重放后，B 的五条独立阶段均可查且无偏移。

## 全量判定

| 用例 | 结果 | 本轮证据 |
|---|---|---|
| M1 | PASS | 12 种新实体及阶段、评估、训练在 JSON 往返、重整合和重开后均可按类型读取，模型版本 3，解释中的 Owner 正确。睡眠状态见 F1。 |
| M2 | PASS | 布尔、非有限、错误单位键、反向和无偏移时间拒绝。16 次/分、36.6 摄氏度 oral、0.98 各有点与均值窗口。42 ms 的 sdnn、rmssd 各一条。 |
| M3 | PASS | 600 秒训练保留 420 活动秒，关联心率统计、同值区间、静息及步行估计和正念可查。专项验证同组明细优先。无额外训练或推算活动量。 |
| M4 | PASS | 重放后 120/80 仅一对，sys、dia 转换可查，两个成员均可反查同一实体。缺成员与异组拒绝，成员单传、未配对渠道项无重复。 |
| M5 | PASS | 同窗 phone、watch 各 2.5 步，active 和 basal 各 10 kcal，步跑 25 m。负量或错误分类拒绝。两日圆环保留模式、报告日、时区、窗口，0/500、600/900、300/1800 和 3/12 各自独立。缺报、未知、显式空和零可区分。 |
| A1 | PASS | 缺失 Owner、错连接、伪造来源归属、跨户阶段与评估拒绝。补测对比账户、渠道、统一记录、回执、档案候选及当前行、睡眠输入、血压成员八表，无意外变更。 |
| A2 | PASS | 同键双户独立，self 为 A，家庭操作结果属于 B。A 无法反查 B 的字段证据渠道 ID 或各类型实体 ID。重放和撤回保持隔离。 |
| P1 | PASS | 十字段逐项核对值、状态、observed_at、latest-field-v1、Owner、单位和体测实体 ID。BMI 保留 count。错误单位、无类型候选、无效日期与越界量拒绝。 |
| P2 | PASS | 空档案四项与无调用者检查通过。空读取及 unknown、not_authorized、unreadable 保留 female，诊断分别可读。explicit_null 仅清该项，血型 A+ 保持。 |
| P3 | PASS | 冻结序列覆盖迟到、同刻冲突、撤回至 70 再至 65、并发写入与重启。补测等值双引用，冲突证据为 72、72、73。BMI 新修订 25 撤回至另一连接 22。 |
| S1 | PASS | 28800 秒在床、23400 睡着、900 清醒，总量缺报。重复段无叠加，补齐 27900，撤尾后观测 25200。重放 ID 稳定，撤窗保留阶段，全撤为空，另一户不变。 |
| S2 | PASS | 异源、未知来源、C2、跨户、越界及双窗歧义不自动归属。显式关联及恢复唯一后仅目标窗计 600 秒。偏移检查见 F2。 |
| S3 | PASS | 变偏移窗口为 06:30–07:30 UTC，保留原偏移。全醒睡眠 0，全 deep 清醒 0。重叠 rem 冲突 600 秒、睡眠并集 3600，叠加 awake 后可确认 3000，总量缺报。非法窗拒绝。 |
| S4 | PASS | main、nap 和默认 unknown 可区分。来源总量 0、400、300、撤回分别读取。评分 75 改 85 再撤评分，评估仍独立关联。撤评估后事件 ID 保持。解释含 sleep-union-v1。 |
| R1 | PASS | 先有体重和阶段，分别用回执插入前触发器中止体重替换和晚到阶段。八表快照各自不变，待办各一项。重启恢复为 75 和 1800 秒。核心提交后确认中断，再恢复队列归零，八表仅账户表变化，未重复写入。 |
| R2 | PASS | 双户同键，重整合、重建保持事件 ID 和有效体重。清 B 的连接后重启重建，B 剩另一连接的 65、一行档案、一行候选、一行测量、零睡眠输入。A 档案及事件未变。 |
| R3 | PASS | 专项 1001 条及独立 4096 条关联均成功。第 4097 条 SLEEP_LIMIT，原快照不变且留一项待办。释放容量后恢复。再注入关联读取错误，回滚并可恢复到 900 秒，远窗未变。查询计划使用 sleep_parent 和 sleep_range。 |
| D1 | PASS | 复核基线范围、修复差异、模型设计、实体表、词汇表、查询文档与路由。家庭 CLI 档案和事件 ID 匹配 ToolChain。demo 重开读取 60、70、80，均值 70，HTML 实际 SHA-256 与 manifest.json 相符。 |

## 边界

渠道头与待办使用合成内存替身，重启重开真实核心库。验收覆盖新投影及其恢复，不证明旧库中已丢失的状态可自动恢复。旧库迁移、Oura 改造、真实平台授权与同步、原生 HealthKit 解析不在本轮范围。未修改候选或冻结材料。
