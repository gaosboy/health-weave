# dashboard 评估契约 v1（待评审，未冻结）

依据已确认的[规格](unit-spec.md)、[需求](request.md)和[计划](plan.md) v1。基线为 54325f7c1184e90d2c04a905f1f18c4fb66ab1e9。本轮按派发使用 72239f8829c40a4187c19064da396358699a6075，core 和 tests 与基线无差异，开始时无本地修改。仅评估一位属主的本地静态导出。后续以提交说明指定的精确候选为准。

| v1 文件 | SHA-256 |
| --- | --- |
| [用例](evaluation-cases-v1.md) | e1a0fa1e6655bf0ee532acc8781a53401a7f248ea13856994abc2681e74e40e7 |
| [执行文件](../../../tests/evaluation/dashboard/test_dashboard.py) | 0991d5b6a07204045bce2d177efb1747298a550bd5d7c1267ed0cf071d2a1b8c |

## 必须满足

| 条款 | 可核验的结果 | 用例 |
| --- | --- | --- |
| C1 命令与身份 | 规格 CLI、默认 self、本机时区、显式家庭属主和 IANA、默认及全局输出根均可用。返回路径、两修订、时区、最新日与实际一致。无调用者且无默认账户、非法身份或时区遵循现有错误约定。 | N1–N4 A1 B3 R1 |
| C2 全量快照 | 两种公共查询完整遍历，21 个注册类型、旧观测及混合账户无遗漏或重复。调用者不变，所有结果同属主、同数据和覆盖修订。不得发布混合或失效快照。 | F0 N2 N3 A2 A4 B1 B2 R1 |
| C3 发布与隐私 | 写锁内复核后原子发布至输出根下的账户 ID/dashboard/index.html。失败保留旧页，重启可刷新，连接清理覆盖注册根且隔离其他账户。私有单文件、安全嵌入最少字段，离线无服务、远程资源、后台进程、数据库或旁路数据依赖。 | N2 N3 A1–A4 B3 R1 |
| C4 日期与统计 | 报告日优先，否则按开始时间。样本依显式时间、开始加偏移、记录日期排序取值。跨日区间保持起止与归属。全历史可切范围、保留断点。各类每日趋势、数值单位、分类计数、聚合标签和量表符合规格，仅证明范围不重叠时允许日总。 | N3 N4 B1 B2 |
| C5 可读性 | 默认全局最新有记录日，完整明细与当前无日期记录可访问。零、缺失、状态可辨。简体中文、未知原文、键盘、空态、规格配色字体、日期对齐及两种布局均可核验。 | B2 B3 |
| C6 交付 | 文档可复现，相关及完整回归、依赖检查、合成 demo 和离源码轮包运行通过。 | R1 |

F0、N1–N4、A1–A4、B1–B3、R1 全部必测。逐例记录候选、环境、命令、期望、实测及证据。全部有证据通过才为 PASS，确认任一必须项失败为 FAIL，无确认失败但前提、工具或证据不足为 BLOCKED。夹具或探针不适配先核实原因，不能据此直接判产品失败。范围变化先更新规格，受影响契约和用例另行版本化、重验并送审。

## 复现

在评估检出根执行。默认使用当前检出下的 `.venv/bin/python`。若在独立工作树中复用同一项目已有的虚拟环境，请先将环境变量 `HEALTH_WEAVE_PYTHON` 设为该环境中 Python 解释器的绝对路径。仅用项目虚拟环境、合成数据和临时目录。浏览器检查需支持本地脚本与中文系统字体。以下第一组用于基线及候选，第二、三组用于候选。

```sh
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
P="${HEALTH_WEAVE_PYTHON:-$PWD/.venv/bin/python}"
git rev-parse HEAD
"$P" -V
shasum -a 256 docs/evaluation-driven/health-dashboard/evaluation-*-v1.md tests/evaluation/dashboard/test_dashboard.py
"$P" -m unittest discover -s tests/evaluation/dashboard -v
```

```sh
"$P" tests/evaluation/dashboard/test_dashboard.py --inspect
"$P" -m unittest discover -s tests -p 'test_applications.py' -v
"$P" -m unittest discover -s tests
"$P" -m pip check
```

轮包检查使用一次性候选源码副本和解包目录。核对 core 与资源确实来自解包目录，浏览器检查后回车释放临时目录。

```sh
"$P" - <<'PY'
import json, os, pathlib, subprocess, sys, tempfile, zipfile
with tempfile.TemporaryDirectory() as tmp:
    base = pathlib.Path(tmp).resolve()
    src = base / 'src'
    src.mkdir()
    subprocess.run(['git', 'checkout-index', '--all', '--prefix='+str(src)+'/'], check=True)
    env = dict(os.environ, PYTHONPATH=str(src))
    subprocess.run([sys.executable, '-m', 'pip', 'wheel', '--no-index', '--no-deps',
                    '--no-build-isolation', '-w', tmp, '.'], cwd=src, env=env, check=True)
    dest = base / 'wheel'
    with zipfile.ZipFile(next(base.glob('*.whl'))) as wheel:
        wheel.extractall(dest)
    env['PYTHONPATH'] = str(dest)
    def run(*args):
        return subprocess.check_output([sys.executable, *args], cwd=base, env=env, text=True)
    print(run('-c', 'import core, core.resources; print(core.__file__, list(core.resources.__path__))'))
    cli = ['-m', 'core', '--runtime-dir', str(base/'runtime')]
    demo = json.loads(run(*cli, 'demo'))['result']
    report = demo['analysis']
    print(report['analysis']['values'])
    for k in ('path', 'manifest_path'):
        assert pathlib.Path(report[k]).is_file()
    print(run(*cli, '--actor', demo['actor_account_id'], '--demo-keys', 'dashboard',
              '--account', demo['account_id'], '--timezone', 'UTC'))
    input('Inspect the dashboard, then press Return. ')
PY
```

## 基线与评审事项

Python 3.15.2，9 个测试方法。F0 通过。N1–N4、A1–A4 在解析 dashboard 时均退出 2，提示 invalid choice。A1 的四个子例分别计数，共 11 次失败。未触达后续故障注入、发布或浏览器验证。本轮不作候选判定。

- 请核对拟采用的成功 JSON 约定。探针按现有 QueryResult 读取 result.data_revision 与 result.coverage_revision，日期按 ISO、显式时区按原 IANA 名核对。规格未固定键名。无日期时只要求清楚表达无最新日。
- A3 按现有 writer.lock 和 os.replace 或 os.rename 注入，A4 用确定性修订变化模拟并发。等效实现若需改变探针，记录理由并重新送审。中断风险通过替换前失败、旧文件逐字节检查、重启和原子路径审查覆盖。无常驻任务、增量恢复协议或远程调用，故不要求断点续传或真实网络超时。
- 资源边界以 1000 条公共页上限、跨页末项可达和离线交互为准。90 秒为子进程防挂起保护。规格没有性能 SLA。屏幕尺寸为抽查点。仅用合成夹具，无真实授权、同步或健康库操作。
