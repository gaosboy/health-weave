# heart-rate-model 独立评估契约 v2（草案，待确认）

依据同目录 request.md、plan.md、unit-spec.md 已确认 v3。基线为干净的 48ba38ac262055dce00e756b1308669388560519。配套 [评估用例 v2](evaluation-cases-v2.md) 与 tests/evaluation/heart_rate_model/v2/test_heart_rate_model.py v2，文件 SHA-256 为 `1ebb9636d435d047a65e185da3cb5a40beec3a1c50c6addb420c8e8a9e0e33a6`。确认后固定版本，范围变化须重新评审。

## 必须满足的条件

|规格 v3 条款|判据和证据|用例|
|---|---|---|
|基线与范围|旧实体仍能解码、验证和查询。候选差异保持已有渠道、实体、存储及数据处理语义，模型与运行文档准确|B01、B02、M01|
|时间维度、平台调查|独立注册 HeartRate。三类互斥值形态、默认闭合、明确开放、单统计量及完整统计均可强类型 JSON 往返。跨渠道同义结果使用同一字段，来源证据和不同子键保留|H01–H03、Q01|
|行为维度|独立注册 HeartRateEstimate。静息和步行允许直接报告，支持观察点、窗口、报告日或行为事件，保留有类型的关系及明确跨度，无推定边界|E01–E04、Q01|
|两实体数值及组合|构造及 decode_payload 都拒绝非法输入。有限非负 bpm 含零和小数。标准统计量按已给上下界含等号验证，代表值独立。跨度仅接受正整数|N01–N04、H02、E01|
|Projection|按实际时刻比较。点和开放窗口仅有开始，闭合窗口与区间严格正长，估计有结束时同样要求正长。日期无法补救非法时间|T01、T02、E01–E04|
|验收结果、计划验证范围|合成投影经现有存储重读，两个选择器及 all 返回准确集合，调用者和所有者隔离。相关回归、全套、依赖与独立 demo 通过|Q01、M02|

平台例子只检验表达能力。来源同起止点先规范为仅 start，模型拒绝双端点。无渠道转换、行为计算、历史迁移、网络请求或新资源预算要求。并发、超时、中断恢复、事务回滚和部分失败沿用既有回归覆盖，本轮没有新增此类执行流程。另以重复同步及重启检验新负载的存储边界。

## 执行与裁定

在评估检出根目录使用已核对的候选快照及v2 评估套件。仅合成输入、内存密钥或 demo 密钥、临时运行目录。记录候选提交、差异、解释器及导入路径、摘要、各命令状态、用例结果和人工证据。先核对以下命令，基线探测运行到独立套件为止。

```bash
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export PYTHONPATH="$PWD:$PWD/tests" PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD
git status --short -uall
"$P" -c 'import core, pathlib, sys; print(sys.version, core.__file__); assert pathlib.Path(core.__file__).resolve().parent == pathlib.Path.cwd() / "core"'
shasum -a 256 tests/evaluation/heart_rate_model/v2/test_heart_rate_model.py
"$P" -m unittest discover -s tests/evaluation/heart_rate_model/v2 -v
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

## v2 对行为事件定位的验证

沿用规格 v3 和仓库已有的 EntityRelation 约定。相较 v1，新增 E02–E04，扩展 Q01 和 M01，保留原有基线及异常用例。

当 start 和 reporting_date 均缺失时，Projection 要求至少一条 `assessment_of` 关联，其 target 的 source、resource、upstream_id 均非空。无需 child_key 或 entity_id。行为事件可为睡眠、运动或生理周期。由集成器选择实际行为事件，Projection 按显式关系语义与来源身份验证，不使用渠道资源白名单或数据库查询。

`derived_from` 表示输入证据。仅有心率样本输入时，缺少独立定位信息的投影必须拒绝。有报告日的估计可只保留该输入关系。输入关系与有效行为事件并存时，顺序不影响定位。关系不能消除对已提供时间的校验。
