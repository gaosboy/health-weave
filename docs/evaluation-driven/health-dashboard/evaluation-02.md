# dashboard 独立验收 02（待用户评审）

**PASS**。已按确认的 submission-02.md 验收候选 `e0b6306c561e66a98fdf0c0c9132694cd02c1b07`。开始时 HEAD 分离，工作区与暂存区均干净。全部必须项通过。[报告 01](evaluation-01.md) 中 R1 / C3 的替换后目录同步故障已复测，刷新保留旧页，首次失败撤销新页，两种情况均可在新进程重试。

## 版本与复现

SHA-256 与冻结及前轮记录一致。

| 文件 | SHA-256 |
| --- | --- |
| [契约 v1](evaluation-contract-v1.md) | 25953feec306ddfe939ca9cc582012e9f430f9b9e012f3b1637f1c3e42ef3ca3 |
| [用例 v1](evaluation-cases-v1.md) | f8c5845bde3d6463103d5fb7017eb732a038bd9ba82ea63eb0d0df4cfa762bf0 |
| [执行文件](../../../tests/evaluation/dashboard/test_dashboard.py) | 0991d5b6a07204045bce2d177efb1747298a550bd5d7c1267ed0cf071d2a1b8c |
| 报告 01 | 31c0034441c5b8c0b6c43779a981b6a9c8615af6ed64da1c9ea1360ae3bf5913 |

macOS，Python 3.15.2、Node 25.8.1、Chrome 158.0.8127.108。仅合成数据与临时运行目录。在候选根执行，D 为本轮忽略目录。复制前轮 w.py、post.py、run.cjs、char.cjs 到 D，新增 pages.py 和 retry.py。前轮证据只读。

```sh
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
export P=/Users/gaosboy/Projects/health-weave/.venv/bin/python D="$PWD/.runtime/dashboard-evaluation-02"
git status --short
git rev-parse HEAD
git diff da8429e HEAD -- core resources tests
shasum -a 256 docs/evaluation-driven/health-dashboard/evaluation-*.md tests/evaluation/dashboard/test_dashboard.py
"$P" -V
node -v
"$P" -m unittest discover -s tests/evaluation/dashboard -v
"$P" -m unittest discover -s tests -p test_dashboard_export.py -v
"$P" -m unittest discover -s tests -p test_applications.py -v
"$P" -m pip check
"$P" -m unittest discover -s tests
"$P" "$D/pages.py"
"$P" "$D/w.py"
"$P" "$D/post.py"
"$P" "$D/retry.py"
(cd "$D" && node run.cjs && node char.cjs)
```

pages.py 以同一解释器运行 tests/evaluation/dashboard/test_dashboard.py --inspect，逐次暂停复制三个页面。w.py 执行冻结轮包脚本，仅将最后的输入暂停换为复制页面。初次临时脚本名 inspect.py 遮蔽标准库，改名 pages.py 后重跑整组页面、轮包及故障检查，以下均为重跑结果。

## R1 / C3 专项证据

- post.py 原样重放前轮探针。上海页刷新 UTC 时持续注入 EIO，退出 1、RUNTIME_UNAVAILABLE，旧字节相等，页面无 UTC 标记，新进程上海重导与原页一致。
- retry.py 使用冻结 Dashboard 的 setUp、legacy 和 cli。分别预置成功上海页或保持目标不存在，各运行一次单次 EIO 和持续 EIO。仅当 os.fstat(fd) 与目标父目录 stat 指向同一对象时拦截 os.fsync。每次调用前记录目标内容，其余描述符透传。
- 四组第一次目录同步均已读到 UTC 新页，第二次同步前已恢复原上海字节或撤销首次页面。四组均退出 1，ok 为假，错误为 RUNTIME_UNAVAILABLE。失败后刷新目录只剩原页，首次目录为空，无临时文件或备份残留。解除注入后分别用 restart=True 启动新进程导出 UTC，四次均返回 2026-01-03，唯一文件与注入前观察到的 UTC 内容逐字节相等，组和其他人无权限。详见 postlog、retrylog。
- core/applications/dashboard.py 190–212、226–233 在每页核对属主与两项修订，在同一写锁内复核并启用 rollback_on_error。core/infrastructure/files.py 12–61、64–74 在替换前硬链接旧文件，替换后同步目录，失败则恢复旧链接或删除首次页面，再尝试同步并传播错误。其他调用默认路径保持原行为。

## 全部用例

| ID | 结果 | 本轮证据 |
| --- | --- | --- |
| F0 | PASS | 21 类注册实体，两路 0000–1000 分页，属主、跨页去重通过。 |
| N1 | PASS | 默认 self 空页仅属调用者，local、最新日 null、两修订 0。 |
| N2 | PASS | L 两进程最新日 01-03，私有单文件；跨输出根清理仅移除家人页，保留 self。 |
| N3 | PASS | 调用者与属主分离，旧三条、21 类和两路尾页完整。M 最新 03-09，数据与覆盖修订 4、2，无私有哨兵、调用者姓名或裸攻击串。 |
| N4 | PASS | 单靠信号跨日，上海最新 03-09，UTC 03-08。 |
| A1 | PASS | 未知调用者、未知属主、非法时区、无调用者四次结构化失败，均未发布。 |
| A2 | PASS | 健康与设备后续页分别注入属主、两修订异常和超时，八次命中，失败保留旧字节，重启恢复。 |
| A3 | PASS | 替换时独立锁竞争失败，替换错误保留旧页，重启恢复。 |
| A4 | PASS | 分别递增数据与覆盖修订，过期检查触发可重试失败，保留旧页，新进程成功。 |
| B1 | PASS | 两时区日期、信号、断点、范围切换符合预期。 |
| B2 | PASS | 上海最新日 21 类趋势与展开明细一致，共 2034 项，UTC 2030 项。 |
| B3 | PASS | 离线、空态、两尺寸、键盘、样式与文本注入检查通过。 |
| R1 | PASS | 原故障及首次发布复测通过，源码、文档、回归、依赖与轮包证据见上下文。 |

## 浏览器与交付证据

- Playwright 使用指定模块与 chromium.launch({channel:'chrome'})，离线上下文打开 file 页面并刷新。监听 request、requestfailed、websocket、console 和 pageerror。browser 仅记录 16 次本地 HTML 加载，无其他资源、失败、套接字、控制台消息或页面异常。charlog 仅有本地导航与键盘观测。新生成的全部截图、各类图表文本和展开明细与前轮对应文件逐字节相同。
- B1。全历史、30 天、7 天起点分别为 01-01、02-08、03-03，终点 03-09。静息心率前三日 60、70、80 bpm，此后空档无连线。上海 8 日为 49 与样本 51，9 日为 99 与样本 88、67、73、明确为空。UTC 8 日含 49、99 以及 51、67、73、空样本，9 日样本仅 88。报告日 9 日的睡眠跨上海 23:59 至次日 00:01，120 秒归 9 日。
- B2。上海观测 7 条，含 −0.4 °C，101–105 bpm 按来源、方法、上下文、统计口径分开。信号 4 项。标签 0000–1000 与攻击文本共 1002 条。设备观测 1001 条 50% 加一条 0%，充电为否。每日活动两条 0 与 200 步显示均值 100（2），17 m 与 31 s 分列，能量未授权。睡眠评估两条 82/100 与 4/5 分列，效率 87%。
- 其余各一条。健康档案 1.73 m、恢复评估待定、身心评估低、正念练习呼吸、休息期 120 秒、睡眠建议偏早、测量组夜间、记录关联包含、分类事件开心、分类区间安静、睡眠时段 120 秒、睡眠阶段深睡 90 秒、步行 44 kcal 和 600 m、生理周期 345 步、设备信息蓝环。无日期环仅在当前区。
- B3。1440×900 分栏、390×844 单列，展开后宽度仍为 1440、390。中文属主、日期口径、最新日与共享刻度可读，五色、中文衬线标题、无衬线正文、等宽数字符合规格。空页无虚构日期。攻击原文可读，图片元素 0，window.evil 未定义。Tab 焦点轮廓 3px，CDP 字符键“标”“记”“近”依次切换类别、指标、范围，Enter 展开每日数值。模拟方向键未改变原生选择框索引，未核实系统弹出菜单行为。
- R1。auto 9/9、dashboard_export 3/3、applications 8/8、full 284/284，pip check 无损坏依赖。wlog 确认 core 与资源来自临时解包目录，demo 报告和清单存在，三值均值 70 bpm。默认输出根的轮包页面离线显示三日 60、70、80 bpm，UTC 最新 01-03 明细 80 bpm。
- 相对前轮产品差异仅涉及上述写入路径。core/applications/cli/main.py 112–114、182–184 与 dashboard.py 67–103、180–225 保持本机时区默认、英文错误、展示字段筛选、安全内嵌和公共查询。core/engine/channel_sync.py 396–475 旧观测选择器与 all 分离。resources/dashboard-zh.html 5–55、87–227 仍为内联资源和文本节点。README.md 73、README-zh.md 74、docs/design/runtime.md 44–46 与使用方式一致。

## 范围与限制

刷新依赖输出文件系统支持硬链接。替换到回滚期间读者可能短暂看到新页，本轮探针确实观察到该窗口。持续 EIO 下确认的是返回时文件状态及新进程重试，未模拟断电、强杀或回滚操作本身再失败。未接触真实平台或健康数据。报告待用户评审。
