# unified-health-model · 独立验收 01

**FAIL**。候选在 M1、S2 两项违反冻结要求。S4 的更新与撤回流程通过，其来源状态丢失计入 M1。建议修复后提交新候选，按 v1 全量复验。未改实现、测试或冻结契约。

## 身份与环境

- 评价工作树 `/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/.local/worktrees/unified-health-model/evaluation`。Darwin，共享 Python 3.15.2。导入的 core.bootstrap 位于本工作树。仅本地规格、合成渠道、临时库和回环回归。
- HEAD `932bf8f93b304a80a04d15c735881035445f5cbc`，树 `034330c83dde612d6ef9c1176ecd473b1441757d`，父提交 `1d03bfad143821de26ff9412f0edb29d18b82ba4`。独立重算完整二进制补丁 SHA-256 `fe2aeb20ee4de7caeb189c96ca7e0e8fcd08d7f90780769171e0833743f6bfc7` 和原始提交内容 SHA-256 `80394047255ce05378bd192cfa418d00c1ea189f31c55d0ce4382bdd538a76eb`，均与提交说明一致。开始与结束跟踪文件无差异，仅两个已冻结测试未跟踪。
- [submission-01.md](submission-01.md) SHA-256 `587a2f32504306975636fd266efd4aed07f83ba42c75e62c8d7655d23a5065c6`。
- [unit-spec.md](unit-spec.md) v3.1 SHA-256 `e5fbd8b0bf243d6305c7f2d2c28cce60a2cc4f40c3063d61fbaba83afd003acb`。
- [evaluation-contract-v1.md](evaluation-contract-v1.md) v1 SHA-256 `5caaf72ac8ae80a4336963a8497c0461b8067542e1a1402e2b49e637d37b0337`。
- [evaluation-cases-v1.md](evaluation-cases-v1.md) v1 SHA-256 `369c1c38c1dc63105cf5520f558ffe7196ee37792bb9ef4967cc483a8e845103`。
- `tests/evaluation/apple_health_model/test_model.py` SHA-256 `18593534d8aea74607a9535e0286f2824cf34d2331e4ceb0abe46c3a4f7dd270`。
- `tests/evaluation/apple_health_model/scenarios.py` SHA-256 `4bcc8d3bea913d3219d5b8d368412b77745163f5cc26d0929c58ee4ed21f4ff1`。

## 执行与结果

按契约复现段核对工作树、版本和散列。另运行以下命令。已审阅 SyntheticChannel 的输入绑定，渠道头及待办为内存替身，重启重开真实核心库。查询和推导均走候选实现。独立补充输入通过 Python 标准输入执行，未写入套件。

```bash
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD HEAD^{tree} HEAD^
git diff --binary --full-index HEAD^ HEAD | shasum -a 256
git cat-file commit HEAD | shasum -a 256
git diff --check HEAD^ HEAD
git diff --exit-code HEAD --
git status --short -uall
"$P" -m unittest discover -s tests/evaluation/apple_health_model -v
"$P" -c 'import runpy, sys; suite=runpy.run_path("tests/evaluation/apple_health_model/scenarios.py"); exec(sys.stdin.read()); suite["run"](factory)' <<'PY'
factory=runpy.run_path("tests/test_unified_health.py")["SyntheticChannel"]
PY
"$P" -m unittest discover -s tests -p test_unified_health.py -v
"$P" -m unittest discover -s tests
"$P" -m pip check
```

冻结直接测试 7/7、P3 与 S1 两段序列、候选专项 7/7、全量 296/296 通过。全量包含候选专项，独立套件另跑。开发环境的 19 个套接字错误在本轮未复现。依赖检查通过，pip 仅提示缓存目录不可写。通过共享环境 health-weave 在 TemporaryDirectory 下运行 demo，重开后查询得 60、70、80，均值 70。report.html 有 HTML 文档头，manifest.json 可解析且有 metadata 和 report_sha256。直接测试覆盖用例的一部分，以下判定同时纳入独立补测。

## 必验结果

| ID | 判定 | 独立观察 |
|---|---|---|
| M1 | FAIL | 注册检查通过。对 12 种新类型及阶段、评估、训练做 JSON 往返、重整合、重启和公开读取，模型版本 3、Owner 及来源可查。来源报告的睡眠总量字段状态在整合时丢失，见 F1。 |
| M2 | PASS | 数值布尔、非有限、错误单位键、逆序和无偏移时间被拒。16 次/分、36.6 摄氏度 oral、0.98 各保留点及均值窗，42 ms 的 sdnn 和 rmssd 各一条。绝对体温与偏差类型分开。 |
| M3 | PASS | 600 秒训练保留 420 秒活动量，缺报未推算。关联心率统计、同值区间、静息和步行估计、正念分别可读。同组点与汇总只保留点，未多出训练。 |
| M4 | PASS | 120/80 重放及成员单传后仅一对。sys、dia 的 mmHg 转换及双向记录链接正确。缺成员、异组构造拒绝，未配对渠道项未生成读数。 |
| M5 | PASS | phone/watch 各 2.5 步，active/basal 各 10 kcal，步跑 25 m。负量、非法类别拒绝。两日报告分别保留 0/500、600/900、运动 300/1800、达标小时 3/12、时区及边界。圆环显式空、未知、缺报和零可区分。 |
| A1 | PASS | 缺 Owner、连接错配、伪造来源、跨户阶段与评估均拒绝。比较两户 accounts、渠道记录、统一记录、回执、候选、档案、睡眠输入和血压关系，拒绝前后相同。 |
| A2 | PASS | 同键分户，self 属 A，A 操作 B 后归 B。A 无法反查 B 的字段渠道记录、睡眠及体测 ID。重放与 B 撤回未改变 A。 |
| P1 | PASS | 十字段分别写入，核对值、时间、状态、latest-field-v1、Owner、BMI count 和身高体重 ID。无类型、错误单位、无效日期及数值边界被拒。 |
| P2 | PASS | 空档案四项和调用者检查通过。空结果、unknown、not_authorized、unreadable 保留 female，有对应诊断。explicit_null 只清该项，血型 A+ 保留。 |
| P3 | PASS | 冻结序列通过，冲突引用含 72、72、73 三条。另验证早开始晚结束的 75 优先于点值 70。BMI 修订为 25 后撤回至另一连接的 22。并发身高与 BMI 重开后均在。 |
| S1 | PASS | 在床 28800、睡着 23400、清醒 900，总量空。补齐 27900、撤尾 25200 且总量空。重复段无累加，重放 ID 稳定。撤窗后阶段仍在，全撤后为空，A 不变。 |
| S2 | FAIL | Y、来源空、C2、异户、越界及双窗歧义不自动归属。显式指向及恢复唯一窗后仅目标窗计 600 秒。未定父窗时输入偏移可泄入查询，见 F2。 |
| S3 | PASS | 变偏移窗口归一到 06:30–07:30 UTC，保留原偏移。全醒睡眠 0，全 deep 清醒 0。重叠 rem 冲突 600 秒，睡着并集 3600。再叠 awake 后可确认睡着 3000，总量空，三条证据可查。非法窗均拒绝。 |
| S4 | PASS | main、nap 的报告总量 400 在缺口下有效。评分 75 改 85 再撤评分，评估仍在。总量改 300 再撤，评估独立，撤评估后事件 ID 稳定。规则 sleep-union-v1 可查。字段状态另见 M1。 |
| R1 | PASS | 先有体重及睡眠，分别在替换体重和补阶段时用 BEFORE INSERT 触发器中止回执。八表快照未变，每次保留一个待办，重启恢复为 75 和 1800 秒。确认前中断时核心已提交，恢复后队列清空、业务行与回执无重复，仅账户表有变化。 |
| R2 | PASS | 双户同键，重整合和重建保持窗口 ID 与有效体重。清 B 的 C 后重启重建，B 剩 C2 的 65、一行候选、一行档案、一行测量、零睡眠输入，A 档案和事件未变。 |
| R3 | PASS | 1001 条跨页及实际 4096 条关联可用。第 4097 条报 SLEEP_LIMIT，快照不变，保留一个待办。撤去大组再恢复成功，远窗未改变。另注入 _bounded 读取异常，回滚并可重试。查询计划使用 sleep_parent、sleep_range。 |
| D1 | PASS | 审阅 15 个文件的变更范围、设计实体表、词汇表、运行说明及公共路由。以 A 调 CLI profile 和 query --entity sleep 指向 B，结果分别匹配 ToolChain 档案与事件 ID。版本和规则可查，回归通过。 |

## F1 · M1 来源报告的睡眠总量状态被覆盖

规格要求区分缺失、未知、显式空和有效零，M1 要求状态往返无损。对没有阶段的来源事件，既没有覆盖推导，也没有新值，应保留原状态或提供可追溯的独立来源状态。实测 unknown、explicit_null、unreadable、not_reported 全部在 query 和 explain 中变成 not_reported，解释中仅有 total_basis=not_reported。零仍为 present。core/engine/sleep.py 第 83、113 行按值是否为空重算并覆盖原字段状态。修复时需区分来源状态和计算结果，并验证阶段补齐后再撤回能恢复原依据。

## F2 · S2 未归属阶段保留任意相对偏移

规格要求只有可确定父区间时使用 offset_seconds。仅输入一个有绝对起止时间的阶段，无事件、无来源标记、无 sleep_id。应保留独立阶段且偏移为空，或拒绝无依据偏移。实际完整写入，查询返回 123，重开、离线重整合及重建后仍为 123。另从合法偏移 600 的已关联阶段修订为无来源阶段，事件成员已清空，阶段仍显示 600，撤窗后仍在。core/engine/sleep.py 第 176 行跳过此类输入，未执行第 153 行清空偏移的逻辑。复核应覆盖独立绝对阶段及从已关联到失去依据的修订。

## 最小复现

在上述环境执行。两段分别使用新临时库，不需要任何平台服务。

```bash
"$P" - <<'PY'
import runpy
from core.language.health import entities as e
F = runpy.run_path("tests/test_unified_health.py")["SyntheticChannel"]
t, u = "2026-02-01T23:00:00+08:00", "2026-02-01T23:10:00+08:00"
with F() as h:
    a, b = h.owners
    for state in ("unknown", "explicit_null", "not_reported", "unreadable"):
        h.submit(b, "win", e.Projection("s", "sleep", e.Sleep("reported", "main"),
                 t, u, field_states={"total_sleep_seconds": state}, native_source="X"))
        r, = h.ops.health.query(account_id=b, entity="sleep").records
        info = h.ops.health.explain(r.entity_id, account_id=b)
        print(state, r.field_states["total_sleep_seconds"],
              info["field_states"]["total_sleep_seconds"], info["sleep"])
with F() as h:
    a, b = h.owners
    h.submit(b, "orphan", e.Projection("s", "sleep_stage_interval",
             e.SleepStageInterval("core", "core", "test", 123, 600), t, u))
    def offset():
        r, = h.ops.health.query(account_id=b, entity="sleep_stage_interval").records
        return r.payload.offset_seconds
    print(offset())
    h.restart()
    h.replay(b)
    h.ops.integration.rebuild(account_id=b)
    print(offset())
PY
```

本轮未执行原生解析、真实同步、旧库迁移或 Oura 改造。渠道模拟不证明真实平台的持久性。两项失败均发生在本单元负责的核心整合与公开读取路径。
