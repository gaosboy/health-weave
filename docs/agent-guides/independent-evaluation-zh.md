# 独立开发与评估

[English](independent-evaluation.md) · [入口](../../AGENTS-zh.md)

本指南定义评估驱动模式下三个角色共用的调度和交接规则。启用条件见 [AGENTS-zh.md](../../AGENTS-zh.md#何时启用评估驱动模式)。主 Session 加载[主智能体指南](main-agent-zh.md)。子 Session 加载共用流程及自己被分配的角色指南，即[评估智能体](evaluation-agent-zh.md)或[开发智能体](development-agent-zh.md)。

## Session 与调度单元边界

主 Session 开启跨会话记忆。每个单元有自己的评估 Session 和开发 Session。两个子角色均关闭跨会话记忆的使用和生成，恢复原 Session 时也保持关闭。同一角色在本单元内各轮都续用自己的 Session，两个角色的历史独立。下一单元重新开启两个 Session。同一个任务一次只推进一个单元。

双方共享指定的仓库基线或候选、当前单元文档及其引用的测试和源码产物。子智能体从这些产物取得任务信息。主智能体的记忆、对话历史、摘要、工具记录及其他角色或单元的私有笔记保持隔离。调度提示词只传角色、单元、阶段和产物路径。子 Session ID 由主智能体保存在调度记录中，恢复时使用明确 ID。记忆开关控制自动上下文传递。若要求读权限层面的隔离，同时限制文件和历史查询工具的访问范围。

## 本地交接文档

主智能体启动评估驱动任务时，先创建 `docs/evaluation-driven/<task-id>/`。需求、决策和计划放在任务根目录。只有一个单元时，单元文档也放在任务根目录。拆成多个单元时，每个单元使用该任务下独立的 `<unit-id>/` 子目录。下表中的「当前单元文档目录」指按此规则确定的目录。

仅在调度中交接当前单元所需的文档路径。保留已审版本和每轮提交，记录安全证据。使用合成数据、平台替身及临时运行目录。真实平台验证按仓库规则另行取得用户授权。目录入口见[评估驱动文档](../evaluation-driven/README.md)。

| 位置 | 文档与内容 |
| --- | --- |
| 任务目录 | `request.md` 和 `plan.md`，主智能体维护。保留原始需求、已确认的澄清、总体方案、单元顺序及依赖。 |
| 当前单元文档目录 | `unit-spec.md`，主智能体维护。记录单元 ID、相关原始需求和决策、范围、当前 Git 基线和有关起始变更、预期结果及允许的检查。相关计划或 SPEC 摘录作为单元输入。 |
| 当前单元文档目录 | `evaluation-contract-v1.md`，评估智能体维护。记录范围、基线、可判定的验收标准、用例 ID、执行命令、预期证据和通过条件。保存所引用的可执行用例并记录测试集版本或摘要。 |
| 当前单元文档目录 | `submission-01.md`，开发智能体维护。记录合约版本及摘要、确切候选提交、受影响接口、开发检查和已知限制。用户要求不提交时，记录基线、完整补丁或快照的摘要和重建步骤，包含相关新增文件。 |
| 当前单元文档目录 | `evaluation-01.md`，评估智能体维护。记录确切候选、合约和测试集版本、环境、命令、逐项结果和证据、发现及总判定 `PASS`、`FAIL` 或 `BLOCKED`。 |
| 任务目录（仅主智能体） | `.local/dispatch-state.jsonl`，主智能体追加调度状态。记录各单元的角色 Session ID、阶段、文档路径及已确认版本、最新提交与报告，以及已验收的候选或阻碍。 |

## 用户审阅与调度门槛

主智能体每次请求用户审阅时，逐份列出文档的实际文件路径、版本及需要审阅的改动。批量提交也须列出每份文档的路径，每次重提时再次列出当前路径。界面支持时提供直达文件的链接。两个子智能体交稿时附上各文件的实际路径和版本。通过本地交接转达反馈，必要时恢复作者原来的角色 Session，在当前阶段协同修改。每次修订均重新提交，直到用户明确确认确切版本。

将确认记入调度状态，下一步使用已确认的版本。审阅待定时停在当前阶段。沉默、等待时间和智能体的判定均不能视为用户确认。用户确认评估报告后，报告仍按其中记录的结论执行。

## 单元执行顺序

1. 主智能体在单元 SPEC 中固定当前基线，取得用户对计划及单元文档的确认，再启动全新的评估 Session。评估智能体编写评估合约和正常、异常用例。主智能体转呈用户审阅，记录获确认的合约与用例版本后才进入实现。
2. 主智能体启动全新的开发 Session，提供用户确认的单元 SPEC 和已冻结合约。开发智能体实现候选并写入编号的提交文档。主智能体在调度评估前将提交文档转呈用户审阅。
3. 用户确认提交文档后，主智能体将路径交给本单元原评估 Session。该 Session 对确切候选执行验收，写入对应的评估报告供用户审阅。所有强制用例通过且有证据时判为 `PASS`，确认有强制用例失败时判为 `FAIL`。缺少必要授权、证据或工具导致无法完成评估，且尚无已确认的失败时判为 `BLOCKED`。
4. `FAIL` 后，恢复原开发 Session，按照用户已确认的报告修正。用户确认新提交文档后恢复原评估 Session。循环审阅和修正，直至确切候选取得 `PASS` 且用户确认该报告。遇到 `BLOCKED`，解决外部阻碍后继续。以已验收结果作为下一单元基线。通过后如再次修改候选，须重新评估。

保留此前的失败证据和报告。所需 Session 丢失或隔离遭破坏时，暂停当前单元并记录阻碍。重新启动单元时，须从约定的基线为两个角色重新开启 Session。

## 处理主会话中的迭代意见

评估驱动模式下，用户在主会话提出的修改或迭代意见进入同一套研发流程，包括开发期间、验收期间和验收后的反馈。评估方案检查完成前，暂停受该意见影响的开发。

1. 主智能体在任务目录记录用户意见和受影响范围，按需更新计划及单元 SPEC，经用户确认后交给评估智能体。改动属于当前单元时，恢复本单元原评估 Session。涉及已关闭单元的后续变更，以已验收候选为基线开新单元，并按标准顺序启动新的评估和开发 Session。
2. **先检查评估方案。** 评估智能体对照变更检查验收标准、正常及异常用例、通过条件和所需证据。需要更新时，提交带新版本的合约及受影响用例，并说明变更原因。现有方案覆盖该意见时，记录沿用版本及理由。检查结论存入当前单元文档目录，由主智能体连同修订文档交用户确认，并记录本轮使用的合约及用例版本。
3. 评估检查获确认后，才启动或恢复开发 Session。开发智能体按已确认的 SPEC 和评估方案实现改动并提交新候选。用户确认提交后，由本轮评估 Session 验收确切候选。新候选取得独立 `PASS` 且用户确认报告后方可交付。保留历轮合约、候选和报告。

## 调度提示词与 Codex 操作

调度提示词限于单元 ID、阶段、对应角色指南和本地输入及输出路径。进入下一研发步骤时，使用用户已确认的输入版本。将下列占位符替换为实际值。每个角色仅加载一种语言的指南。

- **启动评估。**「单元 `<unit-id>`，评估智能体，合约设计阶段。加载 `docs/agent-guides/evaluation-agent-zh.md`。读取 `<unit-dir>/unit-spec.md`，编写 `<unit-dir>/evaluation-contract-v1.md` 和对应的正常、异常用例。」
- **启动开发。**「单元 `<unit-id>`，开发智能体，实现阶段。加载 `docs/agent-guides/development-agent-zh.md`。读取 `<unit-dir>` 下的单元 SPEC 和评估合约，完成实现并写入 `<unit-dir>/submission-01.md`。」
- **恢复评估。**「单元 `<unit-id>`，评估智能体，验收阶段。按 `docs/agent-guides/evaluation-agent-zh.md` 及本单元合约和用例执行。读取 `<unit-dir>/submission-<round>.md`，写入 `<unit-dir>/evaluation-<round>.md`。」
- **恢复开发。**「单元 `<unit-id>`，开发智能体，修正阶段。按 `docs/agent-guides/development-agent-zh.md` 及本单元 SPEC 和合约执行。修正 `<unit-dir>/evaluation-<round>.md` 中的发现，在 `<unit-dir>` 写入下一轮提交文档。」

`<unit-dir>` 与命令中的 `UNIT_DIR` 均指当前单元文档目录。每次调度应传入准确的可读和可写文档路径。

自动调度前核对运行入口支持全新的根 Session、按角色持久恢复、记忆开关及任务状态跟踪。使用支持的 Codex CLI 时，主 Session 须开启 Memories 并允许使用和生成记忆。下面的交互式命令用于启动主 Session 时开启该功能。子智能体的 Git 工作树单独准备，使用绝对路径，从 JSON 事件记录每个新 Session 的 ID。恢复时沿用原角色的工作树、单元目录及记忆设置。子 Session 须持久化以延续本角色的上下文。核对工作区配置、连接器和文件权限符合前面的隔离规则。[Codex CLI 命令](https://learn.chatgpt.com/docs/developer-commands?surface=cli) · [Codex 记忆配置](https://learn.chatgpt.com/docs/config-file/config-reference)

```sh
# Start the main Session when needed.
codex --enable memories -C "$REPO_ROOT"

# Start one fresh child Session for this unit and role.
codex exec --ignore-user-config --disable memories --sandbox workspace-write \
  -C "$ROLE_WORKTREE" --add-dir "$UNIT_DIR" --json - < "$ROLE_PROMPT"

# Continue that role in the same unit.
codex exec --ignore-user-config --disable memories --sandbox workspace-write \
  -C "$ROLE_WORKTREE" --add-dir "$UNIT_DIR" --json resume "$ROLE_SESSION_ID" - < "$ROLE_PROMPT"
```

无法自动调度时，保留主 Session 负责协调，请用户为当前单元手动开启两个关闭 Memories 的新子 Session。先启动评估，合约冻结后启动开发。向用户提供对应启动提示词和交接路径，后续按角色回到原 Session 继续。进入下一单元时另开一对。如果无法维持隔离或同角色的上下文延续，则保留当前单元待处理。
