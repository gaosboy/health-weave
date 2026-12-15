# unified-health-model · 独立验收契约 v1

冻结于开发前。基线为干净的 `1d03bfad143821de26ff9412f0edb29d18b82ba4`。本目录 [unit-spec.md](unit-spec.md) v3.1 的 SHA-256 为 `e5fbd8b0bf243d6305c7f2d2c28cce60a2cc4f40c3063d61fbaba83afd003acb`。[evaluation-cases-v1.md](evaluation-cases-v1.md) v1 的 SHA-256 为 `369c1c38c1dc63105cf5520f558ffe7196ee37792bb9ef4967cc483a8e845103`。该文档的两条 SHA-256 清单固定可执行套件 v1。主会话单独保存，验收时放回候选根目录下相同相对位置。

## 强制判据

- M1–M5 验证映射表全部首批类型的注册、类型化往返、有效范围、时间、单位、证据、缺失与真实零及各类统计口径。以合成投影验证可表达性与持久查询。
- A1–A2 要求所有独立实体和派生数据归属唯一，调用者不变，非法输入无副作用，关联和自然键按 Owner 隔离。
- P1–P3 要求独立账户档案、逐字段证据与历史一致，实际时刻选值，冲突和回退可解释，并发不丢字段。
- S1–S4 要求事件、阶段和评估分别可查，关联唯一且有证据，时间并集、覆盖和冲突符合用例的逐步预期。
- R1–R3 要求核心事务全有或全无，失败可恢复，重放幂等，清理彻底，重建等价，关联计算有界且局部。
- D1 要求公共文档、模型和规则版本与行为一致。核查代码范围、测试和既有公共路径。

只使用本地规格、合成修订、临时运行目录和测试密钥。排除原生 HealthKit 解析、HTTP、真实授权与同步、后续领域树、Oura 改造、旧库迁移和旧投影兼容。无网络下游超时判据，存储及关联失败由 R1、R3 覆盖。规格未给吞吐或延时指标，按查询边界及影响范围判定。无待裁决的行为歧义。构造接口绑定按用例文档处理，实质需求变化由主会话先修订规格并重新定版。

## 验收复现

在指定评价工作树中核对编号提交的完整候选哈希。若使用密封临时副本，切到其根目录并核对快照摘要。UNIT 指向本契约目录。以下命令按行独立检查退出状态。

```bash
UNIT=/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/unified-health-model
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD
git status --short
git diff --check 1d03bfad143821de26ff9412f0edb29d18b82ba4 HEAD
git diff --stat 1d03bfad143821de26ff9412f0edb29d18b82ba4 HEAD
shasum -a 256 "$UNIT/unit-spec.md" "$UNIT/evaluation-contract-v1.md" "$UNIT/evaluation-cases-v1.md"
grep -E '^[0-9a-f]{64}  tests/' "$UNIT/evaluation-cases-v1.md" | shasum -a 256 -c -
"$P" -V
"$P" -c 'import core.bootstrap; print(core.bootstrap.__file__)'
"$P" -m unittest discover -s tests/evaluation/apple_health_model -v
"$P" -m unittest discover -s tests
"$P" -m pip check
"$P" -c 'import tempfile, subprocess, sys; t=tempfile.TemporaryDirectory(); subprocess.run([sys.executable.rsplit("/",1)[0]+"/health-weave","--runtime-dir",t.name,"demo"],check=True); print([p.name for p in __import__("pathlib").Path(t.name).rglob("*") if p.suffix in (".html",".json")])'
```

另在同一环境执行以下入口，标准输入提供用例约定的 factory 定义并以 EOF 结束。候选接口确定后由评价方在报告附完整输入。不得将未执行场景算作通过。

```bash
"$P" -c 'import runpy, sys; suite=runpy.run_path("tests/evaluation/apple_health_model/scenarios.py"); exec(sys.stdin.read()); suite["run"](factory)'
```

基线使用共享 Python 3.15.2，直接套件运行七项，A1 通过，其余六项存在预期差异，包括未注册类型、缺少 profile、阶段偏移不可空及档案字段不足。场景模块已加载检查，基线缺少必要投影和查询，未执行其行为序列。

## 证据与结论

每轮记录候选、版本和摘要、环境、命令、绑定、各 ID 的实际公开结果和必要的持久状态差异、异常及复现。核对 demo 的 60、70、80 和平均 70、报告与清单。回归失败需与基线同环境比对，区分环境阻塞和候选缺陷。全部必验行有独立通过证据、无新增回归才为 PASS。任一确认违反为 FAIL。无确认失败但必要证据、环境或授权缺失为 BLOCKED。每轮重跑全部用例，保留历史失败记录。
