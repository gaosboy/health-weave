# Oura 心率整合独立评估契约 v1（草案）

单元 `oura-heart-rate-integration`。阶段为实现前契约设计，等待用户确认，尚未冻结。本文只记录基线探测。依据 [需求 v1](request.md)、[计划 v1](plan.md)、[规格 v1](unit-spec.md)，三份文件 SHA-256 依次为

- `5afe69971819029beab885fb0ead8cf9be1f8047ccf3c356ae94dc3195158f0f`
- `1e23fd3d16f83763c6d6872cc80327e2b7adc7636a2634404ceced0e7158c69d`
- `59e4343b9b376a2d32804bfbb1c3341abe92edfbc73a6b10e756499ef00ad052`

评估基线为独立 detached HEAD `5fb001f5c01ceb3af172adb0490f516a42e8b044`。起始 Git 状态、工作区差异与暂存差异均为空。执行环境为项目已有 Python 3.15.2，使用 unittest。固定资产如下。

| 版本 | 相对位置 | SHA-256 |
|---|---|---|
| 用例 v1 | 单元目录 [evaluation-cases-v1.md](evaluation-cases-v1.md) | `ca6881e542e1fc4ba2ad39036bc79f65c63dbb2dc776d8123cb97bc8d0bfc694` |
| 独立套件 v1 | 评估工作树 tests/evaluation/oura_heart_rate_integration/test_contract.py | `b9102861f24806e4766d6ae788f33618e9ea43635c270b57194ab54c382505d7` |

契约自身摘要由交接消息给出。后续仅对用户确认的提交执行验收，记录 HEAD、测试摘要、环境、各用例证据及复现。重提时完整复测，保留先前失败。范围或断言发生实质变更需修订版本再确认。

## 验收标准

1. **时间、采样与归属（R01–R05、P01、P03）**。直接来源六枚举均为点。数组从各自起点按原位乘正间距定位，缺口消耗时间，零是值。父事件和原索引决定样本归属。统计按睡眠闭合区间合为一条，允许任意已知单项。仅主睡眠有最低值时产生一条静息估计，指向同一睡眠和该统计并说明输入与推导。无效时间或数值不写入半套结果。
2. **语义、身份与文档（R06–R09、D01–D02、M01–M02）**。两种 Observation 和 SignalSeries 退出 BPM，HRV、运动和原生贡献分数保留。版本变更可从规则、来源血缘和输出身份核验。移除单来源及禁止合并规约，不要求新增通用匹配、重写存储、转换旧库或改历史报告。保留平台字段、快照、追溯与事务。
3. **持久化和故障（P01–P07、B01–B02）**。真实 Link 加平台替身，确认先持久化渠道证据，再提交统一输出和回执，最后确认待办。公开查询、解释、双向关联和账户范围相互一致。相同修订重放幂等，更新按稳定键替换，删除只撤回目标事件。逐修订预检全部投影，4096 含边界，4097 在构造前拒绝。空位计入 32768 个解码位置。超限不丢修订、不覆盖旧结果、不误确认。超时、混合成败、确认中断与重启分别核验。并发沿用现有租约与进程恢复回归，未新增并发协议或吞吐目标。
4. **应用（A01–A03、X02、X03）**。真实 demo、query、分析和报告均使用步数。合成 Oura 数据经实际仪表板导出，新实体各字段可展示，采样、统计和行为分组准确。保留既有入口，不能通过跳过失败夹具来证明覆盖。
5. **清理（T01、X01）**。仅对自动生成的临时合成库预览、应用、比较保留项并重建。默认本地运行目录由主会话独立操作与核验，不在评估进程接触范围。禁止读取真实账户、运行资料、凭据、归档、日志或连接平台。

## 需要主会话裁定的解释

- **既有仪表板评估文件的维护范围**。规格要求相应测试和仪表板回归，明确保留历史评估报告。基线现有 tests/evaluation/dashboard/test_dashboard.py 的混合夹具直接构造旧载体且漏列两个新类型。建议将该可执行夹具列为允许更新的相应测试，X03 九例全部必过，保留历史报告。如该文件必须保持冻结，请在实现前指定等价替代覆盖和 X03 的判定范围。未经确认不把既有四例失败归咎于候选。
- **版本与引用**。规格未指定版本号或键文本。草案按基线公开结构检查 OuraIntegrator.version、rule_version 和来源 model_version 离开 1，新心率键不与旧异型键相撞。不强制改平台 schema、改变所有非心率键或添加 OriginIdentity。按既有实体关系用 assessment_of 指睡眠、derived_from 指该统计。字段路径沿用斜线表示，原位可在路径或显式索引中。若拟允许仅在自由血缘中关联估计而省略类型化关系，需明确调整 R04、P01。
- **步数统计和显示**。规格未给具体合成值或统计字段名。草案沿用三个样本，检查 count、至少一个可复算的步数统计（键含 step）及相符报告，不指定数值或特定均值。显示按现有仪表板内嵌模型区分行为及统计。A03 涵盖已验收的区间单值和 walking 展示，不要求 Oura 产生这两类。若允许更换分析输出结构，请先确定等价观察点。
- **异常输入**。正间距和已验收时间契约明确。规格未规定每种坏数据的错误码。R05 按现有整合器拒绝无效输入，P07 按渠道已提交的无效间距保留待办，仅预算故障固定 MAPPING_BUDGET。不对平台契约之外的未来枚举或损坏原始 JSON 新增产品要求。

## 运行命令与证据

从以下工作树运行。基线检查 HEAD 等于 BASE。候选阶段应在同一评估工作树核对提交书所列确切 HEAD 并保留独立套件。每条命令分别记录退出状态，不因预期的基线断言失败中止后续检查。

```bash
D=/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/oura-heart-rate-integration
cd "$D/.local/worktrees/oura-heart-rate-integration/evaluation"
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
S=tests/evaluation/oura_heart_rate_integration
BASE=5fb001f5c01ceb3af172adb0490f516a42e8b044
export PYTHONDONTWRITEBYTECODE=1
git status -sb
git rev-parse HEAD
git diff --stat
git diff --cached --stat
"$P" -V
"$P" -c 'from pathlib import Path; import core; assert Path(core.__file__).resolve()==Path("core/__init__.py").resolve(); print(core.__file__)'
shasum -a 256 "$D"/{request,plan,unit-spec,evaluation-contract-v1,evaluation-cases-v1}.md "$S/test_contract.py"
"$P" -m unittest discover -s "$S" -v
```

套件加载时再次断言 cwd 与 core.__file__。按编号复现可在最后一行追加 `-k test_P04_` 等筛选项。T01 内部唯一清理脚本入口为 `"$P" -B tests/reset_runtime.py --runtime-dir "$TEMP/runtime" --unified-data`，TEMP 由用例 TemporaryDirectory 创建，应用时追加 `--apply`。只通过 T01 调用，不独立展开该模板。

```bash
"$P" -m unittest discover -s tests -p test_reset_runtime.py -k test_unified_reset_preserves -k test_active_sync_lease -k test_failed_core_clear -k test_busy_writer -v
"$P" -m unittest discover -s tests -p test_language.py
"$P" -m unittest discover -s tests -p test_oura_mapping.py
"$P" -m unittest discover -s tests -p test_oura_sync.py
"$P" -m unittest discover -s tests -p test_applications.py
"$P" -m unittest discover -s tests -p test_dashboard_export.py
"$P" -m unittest discover -s tests/evaluation/dashboard -v
```

首行是 X01，中间五行是 X02，末行是 X03。M01、M02 对照以下结果逐项核读，检索命中只是定位线索。检查候选差异、既有回归未被削弱，以及快照和历史报告保持原状。

```bash
git diff --check "$BASE" HEAD
git diff --name-status "$BASE" HEAD
git diff "$BASE" HEAD -- core resources tests README.md README-zh.md docs/agent-guides docs/design docs/glossary.md docs/oura-api docs/superpowers
git grep -niE 'single.source|one (channel|source)|only one|stay separate|单一来源|单源|一条.*来源|一条渠道|合并|填补' -- AGENTS.md AGENTS-zh.md docs/agent-guides docs/design docs/glossary.md docs/superpowers/*/*channel-integrat*
git grep -niE 'heart.?rate|bpm|心率|step_count' -- README.md README-zh.md core resources tests docs/agent-guides docs/design docs/glossary.md docs/oura-api/mapping.md docs/oura-api/runtime.md
git status --short -uall
```

## 基线探测（不构成候选结论）

- Python 3.15.2，导入位置为上述评估工作树的 core/__init__.py。独立套件运行 24 个方法，5 个全通过（R06、R08、P06、P07、T01），其余 19 个方法触发 58 个失败断言（含子用例），无执行错误。失败方法后续断言仍待候选实测。
- R01 六来源均产出 observation，R02 每事件仅 2 条而期望 3 条。R03 未形成新统计，R04 缺估计，R05 未拒绝矛盾统计和零长窗口。R07 旧注册可用，R09 版本仍为 1。B01 分别得到 33、35、37 条。B02 三个逐点超限夹具在拒绝前进入构造，32769 空位的已有保护有效。
- P01 新心率 0/11，P02 其他账户 self 隔离检查通过但显式目标 0/1，P03 两睡眠 8/10。P04 超预算仍成功，P05 临时故障重试完成却无估计。P06 确认中断重放无重复，P07 坏修订单独待办。T01 合成库预览、清理、保留及重建均完成。
- A01 缺第二个 48，A02 仍返回 resting_heart_rate/bpm，A03 直接展示缺 bpm 或 minimum_bpm 映射。D01 八处原句存在，D02 清单仍指旧载体。
- X01 四例通过。X02 各运行 8、24、25、8、3 例，均通过。X03 运行 9 例，A2_pages、F0_fixture、N3_mixed、N4_signal_latest 四例在 mixed 的类型集合比较失败，缺 HeartRate 与 HeartRateEstimate，其余五例通过。

## 判定条件

用户确认后按冻结版本执行。所有必测方法、子用例、X01–X02、M01–M02 以及确认后的 X03 范围均须有证据，无跳过、异常或已确认偏差才能给出 PASS。任何必测项确认违反要求即 FAIL。若无已确认失败而候选、工具、权限或必要证据不足则 BLOCKED。未确认的解释先交主会话澄清，不把未约定的实现细节当作失败。实际运行目录操作单独由主会话负责。本阶段不签发评估报告。
