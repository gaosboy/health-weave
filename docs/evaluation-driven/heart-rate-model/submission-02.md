# heart-rate-model 开发提交 02（v1，待用户评审）

本次评审候选为 `3316d33b16fe01dbdbed57dad90940c0eb51f883`。用户确认本轮仅新增心率模型，上下游兼容留至后续处理。提交 01 所指的 `30d7ff52ee1865d8570fbc98bfc808c40a6cea8c` 包含额外的渠道能力调整及其回归测试，已随提交 01 撤回。本次原样复用首次实现，保留提交 01 供追溯。开发工作树仍停在上述撤回的提交，未切换、暂存、改写或新增提交。

## 固定版本

- 直接父提交（基线）为 `48ba38ac262055dce00e756b1308669388560519`，候选 Git 树为 `65fd1bb55193c4e5547f27b983e245f97b61aec8`。
- 依据已确认的 [规格 v3](unit-spec.md) 和 [范围复核 01](evaluation-scope-review-01.md)。
- [评估契约 v3](evaluation-contract-v3.md) SHA-256 为 `1b60094f852efd08e4795243a4810309d9480402cfb48d35a322c926e328bb4b`。
- [评估用例 v3](evaluation-cases-v3.md) SHA-256 为 `f7a1d0f728d1777a45624b886ac7e96831002bac43c031a2d927a4a528be7f34`。
- 原样使用冻结套件 v2 的 `test_heart_rate_model.py`，SHA-256 为 `1ebb9636d435d047a65e185da3cb5a40beec3a1c50c6addb420c8e8a9e0e33a6`，按契约 v3 筛选。

## 基线至候选的差异核查（M01）

开发会话审阅了两个指定提交之间的完整差异，共四个文件，新增 142 行、删除 9 行。`git diff --check` 退出码为 0。以下行号对应候选快照。

- `core/language/health/entities.py` 第 135–187 行定义两种负载，第 470 行注册 `heart_rate` 和 `heart_rate_estimate`，复用现有强类型解码。HeartRate 区分点、区间单值及窗口统计，代表值独立于标准统计上下界。HeartRateEstimate 支持静息、步行和可选的正整数跨度。两类 bpm 均要求有限非负数。
- 同文件第 520–526、550–563 行按带时区的实际时刻校验边界。点及开放窗口只有开始，区间及闭合窗口要求正时长。估计有结束时也须有更早的开始。缺少开始及报告日时，估计须通过 `assessment_of` 关联行为事件，目标的 `source`、`resource`、`upstream_id` 均须非空。该检查不查库、不设资源白名单。`derived_from` 和跨度均不能单独定位。
- `tests/test_language.py` 第 54 行起新增三项模型测试。`docs/design/health-model.md` 第 39–40、53–65 行说明两类实体和语义，`docs/design/runtime.md` 第 17 行说明统一查询选择器。
- 唯一生产代码变更位于模型定义和验证文件。差异中没有迁移、回填、启动时重写或其他改写已有记录的路径，也没有渠道逻辑、存储实现或消费者改动。未读取或修改既有运行数据。

## 开发验证

开发会话从指定候选的 Git 归档创建临时快照，使用项目 Python 3.15.2，在快照根目录断言 `core` 导入自该快照的 `core/__init__.py`。仅使用合成夹具、内存密钥及临时目录，未调用真实平台。验证后临时快照已清理。

| 检查 | 开发会话结果 |
| --- | --- |
| 冻结套件 v2 按 v3 筛选 | 恰好执行 H01–H03、E01–E04、N01–N04、T01–T02、Q01，14 项全部通过，0.101 秒，退出码 0，无跳过 |
| Q01 统一存储与公开查询 | 两类各 4 条，`all` 共 8 条，调用者与目标所有者隔离。重复输入及重开临时库后记录集合与 ID 稳定 |
| `test_language.HeartRateTests` | 采样与窗口边界、代表值与统计上下界、估计定位三项均通过，0.002 秒，退出码 0，无跳过 |

主会话另在同一候选的独立归档快照中运行了上述 14 项筛选用例与 3 项模型测试，反馈均通过。两次结果分别记录，不重复计数。按 v3 排除 B01、B02，取消 M02。本轮未验证旧负载、适配器能力、展示或其他上下游兼容性。

## 复现步骤

从指定开发工作树执行，显式指定候选提交。下列临时目录由复现者在检查结束后清理。

```bash
set -eo pipefail
B=48ba38ac262055dce00e756b1308669388560519
C=3316d33b16fe01dbdbed57dad90940c0eb51f883
R=/Users/gaosboy/Projects/health-weave
P=$R/.venv/bin/python
S=$R/docs/evaluation-driven/heart-rate-model/.local/worktrees/heart-rate-model/evaluation/tests/evaluation/heart_rate_model/v2
git rev-parse "$C^" "$C^{tree}"
git diff --check "$B" "$C"
git diff --stat "$B" "$C"
git diff "$B" "$C"
shasum -a 256 "$S/test_heart_rate_model.py"
D=$(mktemp -d)
git archive "$C" | tar -xf - -C "$D"
cd "$D"
export PYTHONPATH="$PWD:$PWD/tests" PYTHONDONTWRITEBYTECODE=1
"$P" -c 'import core,pathlib,sys; print(sys.version,core.__file__); assert pathlib.Path(core.__file__).resolve().parent == pathlib.Path.cwd() / "core"'
"$P" -m unittest discover -s "$S" -v -k test_h0 -k test_e0 -k test_n0 -k test_t0 -k test_q0
"$P" -m unittest -v test_language.HeartRateTests
```

本文仅记录开发提交及验证结果，交主会话供用户评审。独立评估须待用户确认本版本后再安排。
