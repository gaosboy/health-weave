# Oura 心率整合开发提交 01（v2，待用户审阅）

单元 `oura-heart-rate-integration`。需求、计划、单元规格均为已确认 v1。开发工作树为单元目录下的 `.local/worktrees/oura-heart-rate-integration/development`，独立 detached HEAD。

- 基线 `5fb001f5c01ceb3af172adb0490f516a42e8b044`
- 本地候选 `9f75a5266137cc34e4135f2ed4426caaae73d03d`，直接父提交为上述基线。38 个文件，新增 226 行，删除 119 行。未合并、未发布。
- [冻结契约 v1](evaluation-contract-v1.md) SHA-256 `529fa33ad7161cb74384df84798ee2d30946dea96359e0975100779c9a2245e0`
- [用例 v1](evaluation-cases-v1.md) SHA-256 `ca6881e542e1fc4ba2ad39036bc79f65c63dbb2dc776d8123cb97bc8d0bfc694`
- 评估工作树 `tests/evaluation/oura_heart_rate_integration/test_contract.py` v1 SHA-256 `b9102861f24806e4766d6ae788f33618e9ea43635c270b57194ab54c382505d7`。按派发确认的解释执行，X03 九例均运行。未修改冻结资产、平台快照或历史评估报告。

## 接口与实现

- `core/adapters/integration/oura/` 的整合器、规则和来源模型版本升至 2，接口版本仍为 1，沿用 OpenAPI 1.43。无需修改 Link、数据库结构或通用身份算法。公开读取沿用 `health.query`、`health.explain` 和 `integration.related`，离线重算沿用 `integration.reintegrate`。
- `measurements.py:6` 将六种来源映射为点，场景保留在血缘中。`heart_rate.py:9` 使用原始下标生成稳定子键与字段路径，保留父事件、起始偏移和间距。空位消耗时间和解码预算，零值产生点。`heart_rate.py:30` 在睡眠起止间汇总可用均值和最低值。仅 long_sleep 有最低值时生成静息估计，assessment_of 指向睡眠，derived_from 指向统计，记录最低值路径和推导公式。保留 HRV、运动信号和 Readiness 原生贡献分数。
- `builder.py:205` 在构造前计入逐点、统计、估计和其他投影。冻结测试覆盖 4096 条边界、4097 条拒绝及 32769 个空位拒绝。异常修订保留渠道证据和待办，旧统一输出不被部分替换。
- `core/language/health/{entities,observation}.py` 移除两类 Observation 和 SignalSeries 的 BPM 注册。`core/applications/dashboard.py:69` 按采样类型、统计字段和行为区分图表。DemoLink 与 SummaryAnalyzer 升至 2，使用 step_count/count。未提供旧数据转换，演示使用新临时目录。
- 更新双语 README、架构、来源接入与验证指引、消费 Skill 模板、Oura 映射清单与运行说明。单来源限制直接从双语架构第 27 行、接入第 26 行、docs/design/architecture.md 第 26、208、240 行、health-model.md 第 138–151 行、docs/glossary.md 第 49 行以及 2026-12-11 渠道整合设计与计划中移除。同步修订 2026-12-09 Oura 设计中的载体描述。Engine 仅改注释，保留账户边界、证据、回执及事务约束。

## 开发验证

从开发工作树根运行，Python 3.15.2，确认 core 导入路径位于该工作树。仅使用合成数据、临时库和平台替身。冻结脚本会校验工作树根，直接跨树发现会触发 Wrong evaluation checkout。开发复测在开发树同相对路径放置逐字节一致的临时副本，运行前后核对摘要，已移除副本。可在具有该脚本的评估工作树按契约复现。

```bash
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export PYTHONDONTWRITEBYTECODE=1
"$P" -m unittest discover -s tests/evaluation/oura_heart_rate_integration -v
"$P" -m unittest discover -s tests -p test_reset_runtime.py -k test_unified_reset_preserves -k test_active_sync_lease -k test_failed_core_clear -k test_busy_writer -v
for name in language oura_mapping oura_sync applications dashboard_export; do
  "$P" -m unittest discover -s tests -p "test_$name.py"
done
"$P" -m unittest discover -s tests/evaluation/dashboard -v
"$P" -m pip check
"$P" -m unittest discover -s tests
```

| 检查 | 开发侧结果 |
| --- | --- |
| 冻结 v1 | 实现前 24 个方法，58 个失败断言。实现后 24 个方法均通过，含 T01 临时清理与重建 |
| X01 | 4 例通过 |
| X02 | 语言 8、映射 26、同步 25、应用 8、仪表板导出 3，均通过。新增最低值为零且均值缺失、非法直接采样两项映射回归 |
| X03 | 更新可执行混合夹具及实体覆盖断言，9 例通过 |
| 隔离演示 | 用 TemporaryDirectory 执行 `"$P" -B -m core --runtime-dir "$TEMP" demo` 及同目录 query。三条步数 60、70、80，数量 3，最小 60、均值 70、最大 80。逐项核对 HTML 与分析，清单 SHA-256 匹配报告，无 BPM 残留 |
| 依赖与差异 | pip check 无损坏依赖。核读工作区及暂存差异，检查相对文件链接，git diff --check 基线至候选无错误，提交后工作树干净 |

## 主会话主机复核（已完成）

主会话在允许本地回环监听的主机上核对了同一开发工作树，确认 HEAD 为 `9f75a5266137cc34e4135f2ed4426caaae73d03d`，工作树干净。主会话在该目录运行 `/Users/gaosboy/Projects/health-weave/.venv/bin/python -m unittest discover -s tests`，退出码为 0，输出为 `Ran 289 tests in 9.649s` 和 `OK`。289 例全部通过，无跳过。主会话另行执行 `git diff --check 5fb001f HEAD`，检查通过。

v2 仅补充主机复核结果。候选源码、确认范围及冻结套件结果均未改变。

### 开发沙箱记录（环境限制已解决）

此前在开发沙箱中运行全套命令 `PYTHONDONTWRITEBYTECODE=1 /Users/gaosboy/Projects/health-weave/.venv/bin/python -m unittest discover -s tests` 退出 1。289 例中 270 例通过，19 例本地监听报错，涉及 test_oura_cli 7 例、test_oura_interaction 7 例、test_oura_raw_transport 5 例。10 例直接报 `PermissionError: [Errno 1] Operation not permitted`，9 例报 `HealthError: Callback port is unavailable; choose --port and register the matching URI with Oura`。上述 19 例均在主机复测中通过。

本开发会话未访问默认运行目录、真实账户、授权或外部平台。默认库清理由主会话独立负责。本轮未实现通用跨渠道匹配或历史库迁移。本文记录开发验证和主会话复核结果，不作独立验收判定。独立评估待用户确认提交说明 v2 后进行。
