# heart-rate-model 独立评估 02（v1，待用户审核）

**裁定 PASS。** 提交 02 的指定候选满足冻结契约 v3。独立执行 14 项自动用例全部通过，人工项 M01 通过。未发现范围内的失败或证据缺口。

## 验证对象与依据

- 候选提交 `3316d33b16fe01dbdbed57dad90940c0eb51f883`
- 候选树 `65fd1bb55193c4e5547f27b983e245f97b61aec8`
- 唯一直接父提交与指定基线一致，为 `48ba38ac262055dce00e756b1308669388560519`

下列 SHA-256 均由评估会话直接计算。提交说明与指定摘要相符，契约、用例和套件与冻结值相符。

|文件与版本|SHA-256|
|---|---|
|unit-spec.md v3|e8321fc0c4af2039f2d02650c43c0b89330073834ce3d952412163cea74b0d8a|
|evaluation-scope-review-01.md 01|8f9b322c45e839755082f27f0bfebdb37b9cb16b4468a865477bc28a93f9c104|
|evaluation-contract-v3.md v3|1b60094f852efd08e4795243a4810309d9480402cfb48d35a322c926e328bb4b|
|evaluation-cases-v3.md v3|f7a1d0f728d1777a45624b886ac7e96831002bac43c031a2d927a4a528be7f34|
|submission-02.md v1|fcfb0d7309c201a41a94e3acc10ac323064af2e6fcddcee3096c725ee5de4e61|
|tests/evaluation/heart_rate_model/v2/test_heart_rate_model.py v2|1ebb9636d435d047a65e185da3cb5a40beec3a1c50c6addb420c8e8a9e0e33a6|

## 独立执行与复现

评估工作树的已跟踪文件及暂存区干净。Git 无法创建工作树 index.lock，检出保留在基线。改用指定提交的 git archive，在 TemporaryDirectory 中解包。git get-tar-commit-id 返回指定提交。对照 git ls-tree -r -z 的清单，逐个按 Git blob 格式计算对象 ID，171 个文件全部匹配。项目 Python 3.15.2，Clang 21.0.0。已断言 core 和 entities 分别从临时归档根下的 core/__init__.py 和 core/language/health/entities.py 导入。测试直接引用评估工作树的冻结文件。临时归档及合成运行目录已自动清理。

以下为从评估工作树根目录复现的命令。S 为原套件目录，R 为一次性临时目录。执行后清理 R。

```bash
set -eo pipefail
C=3316d33b16fe01dbdbed57dad90940c0eb51f883
B=48ba38ac262055dce00e756b1308669388560519
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
S="$PWD/tests/evaluation/heart_rate_model/v2"
git show -s --format='%H %T %P' "$C"
shasum -a 256 "$S/test_heart_rate_model.py"
R=$(mktemp -d)
git archive "$C" | tar -xf - -C "$R"
(
  cd "$R"
  export PYTHONPATH="$PWD:$PWD/tests" PYTHONDONTWRITEBYTECODE=1
  "$P" -c 'import core, pathlib, sys; from core.language.health import entities; print(sys.version, core.__file__, entities.__file__); assert pathlib.Path(core.__file__).resolve()==pathlib.Path.cwd()/"core/__init__.py"; assert pathlib.Path(entities.__file__).resolve()==pathlib.Path.cwd()/"core/language/health/entities.py"'
  "$P" -m unittest discover -s "$S" -v -k test_h0 -k test_e0 -k test_n0 -k test_t0 -k test_q0
)
git diff --check "$B" "$C"
git diff --stat "$B" "$C"
git diff "$B" "$C"
```

## 自动用例证据

unittest 输出 Ran 14 tests in 0.101s，OK，退出码 0，无跳过、失败或错误。以下结果来自冻结用例断言。正例核对注册类、字段和强类型 JSON 往返，负例按各入口检查异常。

|用例|结果|观察证据|
|---|---|---|
|H01|通过|静止背景点 0、区间单值 70.5、活动点 81.25 均为 HeartRate，仅区间带结束。|
|H02|通过|标准范围 50–90 可与代表值 120 并存。全零、单侧等界、五字段各自单独给零或小数均有效，缺项为空，默认闭合。|
|H03|通过|合成睡眠、查询和两分钟统计共用 mean_bpm。日及活动最高保留各自边界，周期开闭有别，来源标签保留。|
|E01|通过|同日报告可区分无跨度和七日静息，步行零值、已知窗口、仅睡眠关联及带日期双关联均有效，无推定时间。|
|E02|通过|自定义运动资源、周期及两种顺序的样本与睡眠混合关系均能定位，无需日期或起止时间。|
|E03|通过|仅样本输入在有报告日时保留，去掉日期后拒绝。睡眠目标配 derived_from 或 contains 也不能独立定位。|
|E04|通过|assessment_of 目标的 source、resource、upstream_id 逐项置空均使无时间投影抛出 ValueError。|
|N01|通过|点、区间、估计及五个统计字段均在构造与解码时拒绝负数、布尔、字符串、NaN 和正负无穷。|
|N02|通过|缺失或未知类型、空窗口、混填、非法开放标志、多代表值、缺值及额外字段均被拒绝。|
|N03|通过|最低 61 高于最高 60 被拒绝。平均或中位 60 低于唯一下界 61 或高于唯一上界 59 也被拒绝。|
|N04|通过|非法行为、缺值、非法跨度、关系元素及未知字段被拒绝。解码同时拒绝嵌套来源引用的额外字段。|
|T01|通过|缺少必需边界、禁止的结束时间、无时区、等时或逆序均被拒绝。无定位、仅跨度及非法报告日也被拒绝。|
|T02|通过|08:00+08:00 到 00:02Z 为正时长，反向拒绝。两实体交换负载类型均被拒绝。|
|Q01|通过|首次写入、重复输入、重新打开临时库后三次核对均得到 heart_rate 4 条、heart_rate_estimate 4 条、all 8 条。各选择器 self 为空，目标账户、ID 集合、负载、时间、日期、pending、静止背景、关系及同窗代表值 55 和 56 保留。|

## M01 范围与模型验证通过

已独立阅读从基线到候选的完整差异。git diff --check 退出码 0。共四个文件，新增 142 行，删除 9 行。下列行号均指候选树。

- core/language/health/entities.py 第 135–163 行定义 HeartRate，复用类型校验并限制非负、采样与统计互斥、标准统计上下界。代表值只参与统计存在性和非负检查，不受标准上下界约束。第 166–179 行定义 HeartRateEstimate，限制行为及正整数跨度。第 181–186 行要求至少一条 assessment_of 及目标三项非空身份，无资源白名单或查库。第 470 行分别注册两种实体，第 517 行复用注册类型解码。
- 同文件第 520–526 行解析时区，第 541–552 行校验类型、字段状态、日期和实际时刻顺序。第 554–563 行对两种新负载要求有结束即有正时长，按采样种类和开放标志核对边界，无开始且无报告日的估计须有行为事件。跨度或输入样本不能单独定位。
- docs/design/health-model.md 第 39–40、53–65 行说明实体、单位、统计与定位规则。docs/design/runtime.md 第 17 行说明两个选择器、all 和账户范围。
- tests/test_language.py 第 1–10、54–93 行为导入与三项模型测试。仅作为差异审查，未运行或计入独立用例。

唯一生产变更位于模型文件。差异没有迁移、回填、启动时重写或其他修改既有记录的路径，没有修改渠道逻辑、应用、消费者或存储实现。此结论来自代码差异，未访问既有健康数据。

## 结论边界

仅评价上述提交和树。Q01 使用合成渠道替身、内存密钥与临时库，注入指定投影。平台样例只验证模型表达能力，未验证真实平台、采集映射、事件真实性、估计算法或上下游兼容。按冻结范围排除 B01、B02 和 M02，未运行通用回归、demo 或渲染检查。报告交主会话供用户审核。
