# dashboard 独立验收 01（待用户评审）

**FAIL**。R1 核查发布失败路径时确认违反 C3。目录同步报错后命令返回失败，但旧页面已被替换。冻结自动用例全部通过，A3 覆盖的故障发生在替换时，未覆盖替换后的错误。

## 对象与环境

按已确认的 submission-01.md 验收。开始时 detached HEAD 为 `da8429e8a62c6c95010fdaf68990deb9e39a365e`，工作区、暂存区干净。与冻结点 `85cda82747dfe6b5b420cfbbaf7329d4ee731fb9` 比较候选差异。三项 SHA-256 均与冻结版本一致。

| 文件 | SHA-256 |
| --- | --- |
| [契约 v1](evaluation-contract-v1.md) | 25953feec306ddfe939ca9cc582012e9f430f9b9e012f3b1637f1c3e42ef3ca3 |
| [用例 v1](evaluation-cases-v1.md) | f8c5845bde3d6463103d5fb7017eb732a038bd9ba82ea63eb0d0df4cfa762bf0 |
| [执行文件](../../../tests/evaluation/dashboard/test_dashboard.py) | 0991d5b6a07204045bce2d177efb1747298a550bd5d7c1267ed0cf071d2a1b8c |

macOS，项目 Python 3.15.2，Node 25.8.1，Playwright 启动 Chrome 158.0.8127.108 无头模式。仅临时合成运行目录。以下命令在候选根运行，P 为同一项目已有虚拟环境解释器，D 为忽略的本地证据目录。

```sh
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
export D="$PWD/.runtime/dashboard-evaluation"
git rev-parse HEAD
git status --short
git diff 85cda82 HEAD -- core resources README.md README-zh.md docs/design/runtime.md ops/skills tests
shasum -a 256 docs/evaluation-driven/health-dashboard/evaluation-*-v1.md tests/evaluation/dashboard/test_dashboard.py
"$P" -V
"$P" -m unittest discover -s tests/evaluation/dashboard -v
"$P" -m unittest discover -s tests -p test_applications.py -v
"$P" -m pip check
"$P" -m unittest discover -s tests
"$P" tests/evaluation/dashboard/test_dashboard.py --inspect
"$P" "$D/w.py"
(cd "$D" && node run.cjs && node char.cjs)
"$P" "$D/post.py"
```

inspect 由子进程逐次暂停，按返回路径分别复制为 sh.html、utc.html、empty.html 再回车。w.py 取契约轮包脚本，仅将末行交互暂停改为复制默认输出为 wheel.html，避免标准输入已用于脚本。浏览器直接打开各副本并刷新。脚本、截图、渲染文本与日志只留在 D，复现步骤见下文。

## R1 失败复现与修复验收点

1. 使用执行文件 Dashboard 的 setUp、legacy 建立 L，cli() 成功导出 Asia/Shanghai，保存 path.read_bytes()。
2. 沿用 A3 的 UTC 参数。用 unittest.mock.patch 包裹 os.fsync，仅当 os.path.samestat(os.fstat(fd), case.path.parent.stat()) 成立时抛出 OSError(5, 'synthetic directory sync failure')，其他调用透传。使用 case.cli(case.command[:-1]+['UTC'], error=True)。
3. C3 要求失败保留旧页。实测退出 1，ok 为假，错误 RUNTIME_UNAVAILABLE，retryable 为假。文件字节已变，内嵌 timezone 为 UTC。解除注入后新进程重导上海成功，字节恢复。普通 OSError 和指定 EIO 各复现一次。证据为 post.py、postlog。
4. core/applications/dashboard.py 226–233 在写锁下调用 atomic_write。core/infrastructure/files.py 12–28 先同步临时文件，20 行替换目标，21–25 行打开并同步父目录。此时异常只能清理临时路径，旧文件没有恢复。core/applications/cli/main.py 227–228 报运行目录不可用。修复后应验证替换前后两类错误的命令结果和磁盘状态一致，失败保留旧页，重启可刷新。不得静默吞掉持久化错误。

## 逐例结果

| 用例 | 结果 | 实测 |
| --- | --- | --- |
| F0 | PASS | 两路分页覆盖注册表 21 类，两组 0000–1000 齐全，属主和跨页去重断言通过。 |
| N1 | PASS | self 空页仅属调用者，local，最新日 null，两修订 0。 |
| N2 | PASS | L 两进程均为 01-03，私有目录与单文件、修订正确。默认配置清理自定义根的家人页，self 保留。 |
| N3 | PASS | 调用者与属主分离，旧三条与两路尾页可达。M 最新 03-09，数据修订 4、覆盖 2，无私有哨兵、调用者姓名或裸攻击串。 |
| N4 | PASS | 仅信号推动最新日，上海 03-09，UTC 03-08。 |
| A1 | PASS | 未知调用者、属主、非法时区、缺少调用者均返回结构化错误，退出 1，无页面。 |
| A2 | PASS | 两路后续页分别注入属主、数据修订、覆盖修订错误与超时，八次命中，失败旧页不变，重启成功。 |
| A3 | PASS | 替换时竞争写锁失败，注入替换错误后旧字节不变，重启成功。 |
| A4 | PASS | 分别递增数据和覆盖修订，两次均触发检查，过期路径返回可重试错误，旧页保留，重启成功。 |
| B1 | PASS | 两时区、切换范围、日期断点与样本见下。 |
| B2 | PASS | 最新日 21 类趋势计数逐项与展开明细吻合，上海共 2034 项，UTC 2030 项。 |
| B3 | PASS | 两视口离线刷新、键盘、空态、注入与样式通过，键盘验证方式见下。 |
| R1 | FAIL | 回归、依赖、轮包及正常查询发布通过。替换后同步错误违反 C3。 |

## 浏览器证据

- B1。依次选择每个类别，展开每日数值，选择 03-09 与 03-08 并展开明细。静息心率 01-01 至 03 为 60、70、80 bpm，之后留白，未补零或连到最新日。7 天、30 天、全历史起点为 03-03、02-08、01-01，共享终点 03-09。上海 8 日为 49 与样本 51，9 日为 99 与样本 88、67、73、明确为空，三有效样本均值 76 bpm。UTC 8 日为 49、99 与 51、67、73、明确为空，9 日样本仅 88。睡眠报告日始终为 9 日，上海 23:59 至次日 00:01，120 s。
- B2。上海 9 日健康观测 7 条，含 −0.4 °C，101–105 bpm 分列 ring/watch、方法 a/b、休息/步行、单点/均值。连续信号 4 项。标签与笔记 1002 条，正则核对标签 0000 至 1000 各一次，另有攻击原文。设备观测 1002 条，1001 次 50% 和一次 0%，充电为否。每日活动 2 条，0 与 200 步显示均值 100（2），目标 17 m 与 31 s 分开，能量未授权。睡眠评估 2 条，82/100 与 4/5 分开，效率 87%。
- 其余各 1 条。健康档案 1.73 m、恢复评估待定、身心评估低、正念练习呼吸、休息期 120 s、睡眠建议偏早、测量组夜间、记录关联包含、分类事件开心、分类区间安静、睡眠时段 120 s、睡眠阶段深睡 90 s、运动步行 44 kcal 和 600 m、生理周期 345 步、设备信息蓝环。无日期环只在当前区。详见 sh1440.charts 与 sh14402026-03-09 等可见文本。
- B3。1440×900 桌面分栏，390×844 单列，展开后文档宽度分别为 1440、390。家人甲、归日说明与最新日可见，空 self 提示暂无带日期记录。计算样式对应规格五色、宋体标题、系统无衬线正文与等宽数字。Tab 聚焦呈 3px 青蓝轮廓。无头 Chrome 原生选择框模拟方向键未改变索引，改用 Tab 和 CDP Input.dispatchKeyEvent 的 char 事件输入“标”“记”“近”，两视口类别、指标、范围索引均从 0 变 1，Enter 展开每日数值。未确认原生弹出菜单方向键行为。攻击文本含结束标签与 img 字样，完整可读，图片元素 0，window.evil 未定义。
- 网络与控制台。上下文 offline，监听 request、requestfailed、websocket、console、pageerror。主浏览器运行仅 16 次本地 HTML 导航及刷新，无其他资源、失败请求、套接字、控制台消息或页面异常。证据为 browser、charlog、sh390.png、sh1440.png、两尺寸 attack 和 empty 截图。

## R1 其余证据

- auto 9/9、apps 8/8、full 283/283，含本地监听回归，pip check 无损坏依赖。wlog 显示 core 和 core.resources 均来自解包目录。demo 三值最小 60、最大 80、均值 70，报告和清单存在。默认 runtime/output 下属主 dashboard/index.html，UTC 最新 01-03。wheel1440.charts 三日为 60、70、80，展开末日 80 bpm。
- core/applications/cli/main.py 112–114、182–184 接入命令。core/applications/dashboard.py 67–103、151–177、180–225 使用本地或指定时区、报告日与采样时间，公共查询依次读取 legacy_observation、健康 all 和设备 all，每页核对属主、两修订及记录属主，过期游标转可重试错误。226–233 在同一锁内重新查询并核对两修订后发布，返回路径、属主、时区、最新日及修订。core/engine/channel_sync.py 396–475 增加独立旧表选择器，原 all 仍限统一表，旧 observation 路由保留。
- 展示模型只取展示字段与来源，未传原始响应或凭据，转义小于号。resources/dashboard-zh.html 5–55、87–139、142–227 使用内联资源、文本节点、分组和相邻日连线。README.md 73、README-zh.md 74、docs/design/runtime.md 44–46、ops/skills/SKILL.md.template 94 与导出入口一致。未改产品、冻结文档或测试。待用户评审后按流程交回修复。
