# heart-rate-model 开发提交 01（v3，已准备好提交用户评审）

开发检出已本地提交，工作区干净。主会话已确认初版在允许回环的环境下通过 287 项测试。本次候选新增一项能力回归，主会话已确认全套 288 项通过。本文仅记录开发验证。

## 版本与范围

- 基线 `48ba38ac262055dce00e756b1308669388560519`，初版 `3316d33b16fe01dbdbed57dad90940c0eb51f883`。
- 本次修正提交即评审候选 `30d7ff52ee1865d8570fbc98bfc808c40a6cea8c`，直接接续初版。
- 已确认规格 unit-spec.md v3，评估契约 evaluation-contract-v2.md v2 的 SHA-256 为 `a23de0f354797c8e7f09e5b485fde456055c31200c11cd773427102f7137270f`。
- 已确认 evaluation-cases-v2.md v2，冻结 test_heart_rate_model.py v2 的 SHA-256 为 `1ebb9636d435d047a65e185da3cb5a40beec3a1c50c6addb420c8e8a9e0e33a6`。实现前后核对契约和套件摘要一致。

## 改动与人工核查

- core/language/health/entities.py 注册 HeartRate 和 HeartRateEstimate，沿用 decode_payload。前者区分点、区间单值、开放或闭合统计窗口，代表值独立于标准统计上下界。后者支持静息与步行估计，跨度不推算边界。Projection 按实际时刻检查正时长，旧实体仍允许等时。仅靠事件定位时要求 assessment_of 的目标来源、资源和上游 ID 非空。derived_from 仅为输入证据。整合器负责选择行为事件，无白名单和查库。
- tests/test_language.py 增加三项合成回归。docs/design/health-model.md「心率采样、统计与行为估计」说明 bpm、时间、统计、采样背景、评分和 SignalSeries 边界。docs/design/runtime.md「公共操作」说明 health.query 两个选择器与 all 的账户范围。两文档本地链接和锚点均已核对。
- 初版 OuraLink.describe 直接公布整个统一注册表，导致 Operations.sources() 多报两种尚未映射的实体。本次仅在 core/adapters/link/oura/__init__.py 的能力声明中排除这两项。通过临时目录和内存密钥调用 Operations.sources()，逐项比较基线注册表，21 个名称及顺序完全相同。统一注册表和 health.query 仍支持两种新实体。
- tests/test_oura_sync.py 新增下列能力回归。修改生产代码前两个实体的子测试均失败，修正后均通过。
- 已审阅两次提交共六个文件的差异和暂存内容。主会话已复核更新后的改动范围，基线至候选的 `git diff --check` 通过。未修改渠道协议、映射、仪表盘、其他消费者、存储、历史记录或估计算法，未使用真实数据、默认运行目录或平台请求，未合并或发布。

## 开发验证

在开发检出根目录执行，Python 3.15.2，已断言 core 来自当前检出。以下为复现命令。主会话已核对候选提交和干净的工作区，并在主机授权本地回环监听后复跑最后一项。

```bash
R=/Users/gaosboy/Projects/health-weave
W=$R/docs/evaluation-driven/heart-rate-model/.local/worktrees/heart-rate-model
cd "$W/development" || exit 1
P=$R/.venv/bin/python
export PYTHONPATH="$PWD:$PWD/tests" PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD
"$P" -m unittest discover -s "$W/evaluation/tests/evaluation/heart_rate_model/v2" -v
"$P" -m unittest test_oura_sync.ActualOuraPipelineTests.test_sources_excludes_unmapped_heart_rate_entities
"$P" -m unittest test_language
"$P" -m unittest test_oura_mapping test_oura_sync test_pipeline
"$P" -m pip check
DEMO=$(mktemp -d) && "$P" -m core --runtime-dir "$DEMO" demo
"$P" -m unittest discover -s tests
```

- 冻结套件基线 16 项中 14 项缺注册，候选 16 项全部通过，无跳过。含两类记录的按账户查询、重复同步和重启重读。
- 模型 8 项、相关回归 70 项（含新增能力回归）全部通过，无跳过。pip check 无依赖冲突。
- 独立临时 demo 成功，3 条合成观测，最低 60、均值 70、最高 80 bpm。已解析清单，HTML 内嵌分析与清单一致，报告 SHA-256 校验通过。临时目录已清理。相对目录为 `output/e66b5b45-6688-4916-90b6-623cd1b330c7/reports/42188a41e207ddf870ab5ff8d2874ba935cf2575e3a337254802b3a809b0d95f/`，文件为 report.html 和 manifest.json。
- 主会话在上述开发检出中对候选 `30d7ff52ee1865d8570fbc98bfc808c40a6cea8c` 执行 `/Users/gaosboy/Projects/health-weave/.venv/bin/python -m unittest discover -s tests`，退出码 0，输出 `Ran 288 tests in 9.539s` 和 `OK`，无跳过。
- 环境说明：同一候选此前在沙箱内执行全套命令，退出码 1。288 项中 269 项通过，零跳过，19 项回环监听相关错误（test_oura_cli 7 项、test_oura_interaction 7 项、test_oura_raw_transport 5 项）。其中 10 项报 PermissionError，9 项报回调端口不可用。主会话允许回环监听后，这 19 项均通过，确认此前错误源于沙箱监听限制。

## 已知限制

主会话分别构造了负载为 `HeartRate` 和 `HeartRateEstimate` 的合成 `HealthRecord`。将任一记录直接传给现有 `dashboard.project` 均触发 `KeyError('bpm')`。后续消费者接入这两类记录时需适配仪表盘展示逻辑。本次确认的范围仅涵盖模型，未改动展示或渠道映射。复现过程未使用任何真实健康数据。
