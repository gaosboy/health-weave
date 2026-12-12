# dashboard 开发提交 01（v1 草稿，待用户确认）

开发检出起点为 `85cda82747dfe6b5b420cfbbaf7329d4ee731fb9`。精确候选为 `da8429e8a62c6c95010fdaf68990deb9e39a365e`。本说明单独提交，复现请检出候选。

[冻结契约 v1](evaluation-contract-v1.md) SHA-256 为 `25953feec306ddfe939ca9cc582012e9f430f9b9e012f3b1637f1c3e42ef3ca3`。用例说明和执行文件的摘要与契约一致，均未改动。

## 接口和实现

- CLI 新增 `health-weave [--runtime-dir PATH] [--output-dir PATH] [--actor ID] dashboard [--account OWNER] [--timezone IANA]`。成功返回 path、account_id、timezone、latest_date、data_revision、coverage_revision。默认调用者取默认账户，默认属主为 self，默认时区返回 local。
- 健康公共查询新增 `entity='legacy_observation'`，仅用于分页读取完整旧观测历史。保留既有 observation 和 all 行为。应用另读健康和设备 all，逐页核对属主及修订，在 writer.lock 内复查后原子替换属主 dashboard/index.html。沿用输出根登记及清理。
- 单文件中文页面按日展示各类记录，指标采用有效样本均值和样本数，分类按次数统计。信号按样本计数。无日期记录另列。共享模板由现有 HTML 打包规则收录，更新了使用说明和开发回归。

## 开发验证

在候选根目录用 Python 3.15.2 和合成临时目录执行。以下命令可复现自动检查。

```sh
export PYTHONPATH="$PWD"
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
"$P" -m unittest discover -s tests -p test_dashboard_export.py
"$P" -m unittest discover -s tests -p test_applications.py
"$P" -m unittest discover -s tests/evaluation/dashboard
"$P" -m unittest discover -s tests
"$P" -m pip check
```

前三组分别通过 2、8、9 项。完整套件运行 283 项，264 项通过，19 项因沙箱限制本地监听而报错，其中 10 项 PermissionError，9 项回调端口不可用。依赖检查及暂存差异空白检查通过。

按契约轮包脚本运行至浏览器暂停前，确认 core 和资源来自一次性解包目录。合成 demo 三条记录最小 60、最大 80、均值 70 bpm，报告与清单存在。默认输出根导出成功，UTC 最新日 2026-01-03。开发回归另核对导出值 60、70、80。

使用冻结夹具生成上海、UTC 和空页，用 Node 模拟 DOM 执行内联脚本，遍历 21 类、指标、日期和展开操作。最新日有 1002 条标签和 1002 条设备观测，上海当日信号为 88、67、73 和明确空值，UTC 仅 88。

## 已知限制

沙箱内 Chrome 启动失败，离线 Chrome 和完整套件的沙箱外审批请求均未成功。未验证真实浏览器的布局、键盘、网络、注入防护及轮包页面显示，模拟 DOM 只能检查脚本逻辑。全量快照需在导出端和浏览器内存中加载，超大历史的性能未测。未接触真实账户或平台。本稿仅供主会话提交用户审阅，尚未进入独立验收。
