# heart-rate-model 独立评估契约 v1（草案，待确认）

依据同目录 request.md、plan.md、unit-spec.md 已确认 v3。基线为干净的 48ba38ac262055dce00e756b1308669388560519。配套 [评估用例 v1](evaluation-cases-v1.md) 与 tests/evaluation/heart_rate_model/test_heart_rate_model.py v1，文件 SHA-256 为 `3589d8d1f8bd34cae4dfb10b95595dcba33ffa58f07458f0a21838d75abc47e0`。确认后固定版本，范围变化须重新评审。

## 必须满足的条件

|规格 v3 条款|判据和证据|用例|
|---|---|---|
|基线与范围|旧实体仍能解码、验证和查询。候选差异保持已有渠道、实体、存储及数据处理语义，模型与运行文档准确|B01、B02、M01|
|时间维度、平台调查|独立注册 HeartRate。三类互斥值形态、默认闭合、明确开放、单统计量及完整统计均可强类型 JSON 往返。跨渠道同义结果使用同一字段，来源证据和不同子键保留|H01–H03、Q01|
|行为维度|独立注册 HeartRateEstimate。静息和步行允许直接报告，支持观察点、窗口、报告日或行为事件，保留有类型的关系及明确跨度，无推定边界|E01、Q01|
|两实体数值及组合|构造及 decode_payload 都拒绝非法输入。有限非负 bpm 含零和小数。标准统计量按已给上下界含等号验证，代表值独立。跨度仅接受正整数|N01–N04、H02、E01|
|Projection|按实际时刻比较。点和开放窗口仅有开始，闭合窗口与区间严格正长，估计有结束时同样要求正长。日期无法补救非法时间|T01、T02、E01|
|验收结果、计划验证范围|合成投影经现有存储重读，两个选择器及 all 返回准确集合，调用者和所有者隔离。相关回归、全套、依赖与独立 demo 通过|Q01、M02|

平台例子只检验表达能力。来源同起止点先规范为仅 start，模型拒绝双端点。无渠道转换、行为计算、历史迁移、网络请求或新资源预算要求。并发、超时、中断恢复、事务回滚和部分失败沿用既有回归覆盖，本轮没有新增此类执行流程。另以重复同步及重启检验新负载的存储边界。

## 执行与裁定

在评估检出根目录使用已核对的候选快照及原评估套件。仅合成输入、内存密钥或 demo 密钥、临时运行目录。记录候选提交、差异、解释器及导入路径、摘要、各命令状态、用例结果和人工证据。先核对以下命令，基线探测运行到独立套件为止。

```bash
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export PYTHONPATH="$PWD:$PWD/tests" PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD
git status --short -uall
"$P" -c 'import core, pathlib, sys; print(sys.version, core.__file__); assert pathlib.Path(core.__file__).resolve().parent == pathlib.Path.cwd() / "core"'
shasum -a 256 tests/evaluation/heart_rate_model/test_heart_rate_model.py
"$P" -m unittest discover -s tests/evaluation/heart_rate_model -v
```

候选阶段另行执行，每项独立记录。临时目录在检查报告后清理。

```bash
BASE=48ba38ac262055dce00e756b1308669388560519
git diff --check "$BASE" HEAD
git diff "$BASE" HEAD
"$P" -m unittest test_oura_mapping test_oura_sync test_pipeline
"$P" -m unittest discover -s tests
"$P" -m pip check
DEMO=$(mktemp -d) && "$P" -m core --runtime-dir "$DEMO" demo
```

全部必测用例含人工项均有通过证据才判 PASS。任一已证实违反判据判 FAIL。没有确认失败但因工具、权限、证据等无法完成时判 BLOCKED。跳过不能代替必测证据。基线探测不构成候选裁定。

## 待主 Session 澄清

没有 start 和 reporting_date 时，Projection 应依据哪个可验证字段或约定判断 relations 指向相关行为事件？仅关联 HeartRate 样本或无关资源是否必须拒绝？现有 SourceReference 只有来源引用，未规定统一行为事件类型标识。v1 覆盖明确睡眠关联、样本与睡眠共同关联、无关联和结构错误，暂不对歧义引用设定分类规则。如新增判据，须先更新规格和相应用例版本。
