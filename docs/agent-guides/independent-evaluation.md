# Independent development and evaluation

[中文](independent-evaluation-zh.md) · [Entry](../../AGENTS.md)

This guide defines dispatch and handoff for all three roles when evaluation-driven mode is enabled. See the [AGENTS entry](../../AGENTS.md#when-to-enable-evaluation-driven-mode) for when to use it. The main Session loads the [main agent guide](main-agent.md). Each child loads the shared workflow and its assigned role guide, either [Evaluation agent](evaluation-agent.md) or [Development agent](development-agent.md).

## Session and unit boundaries

The main Session runs with cross-session memory enabled. Give each unit its own evaluation Session and development Session. Disable both the use and creation of cross-session memories for both child roles, including on resume. Each role continues its own Session for all rounds in that unit. The two roles have separate histories. The next unit starts with two new Sessions. Only one unit of a task is active at a time.

Share the assigned repository baseline or candidate, the unit documents, and the test or source artifacts the documents reference. Child Sessions receive unit inputs through these artifacts. Keep main-agent memories, conversation history, summaries, tool traces and private notes from other roles or units out of child inputs. The main agent passes role, unit, phase and artifact paths in dispatch prompts. Keep child Session IDs in the main agent's dispatch record and use explicit IDs for resume. Memory settings govern automatic context handoff. Where strict read isolation is required, scope filesystem and history tools accordingly as well.

## Local handoff documents

At the start of an evaluation-driven task, the main agent creates `docs/evaluation-driven/<task-id>/`. Store the request, decisions, and plan at the task root. For a single-unit task, also store unit documents at the task root. For a multi-unit task, give each unit a separate `<unit-id>/` directly under the task directory. The table calls the resulting path the active unit document directory.

Pass only the document paths needed for the active unit. Keep reviewed versions and each round of handoff. Use synthetic data, platform doubles, temporary stores, and safe evidence. Real-platform checks require separate user authorization. See the [evaluation-driven directory](../evaluation-driven/README.md) for the layout.

| Location | Document and contents |
| --- | --- |
| Task | `request.md` and `plan.md`, owned by the main agent. Preserve the original request, approved clarifications, overall approach, ordered units and dependencies. |
| Active unit document directory | `unit-spec.md`, owned by the main agent. Record the unit ID, relevant original requirements and decisions, scope, current Git baseline and relevant starting changes, expected outcome and permitted checks. Provide any relevant plan or SPEC excerpts as unit inputs. |
| Active unit document directory | `evaluation-contract-v1.md`, owned by the evaluation agent. Record scope, baseline, measurable acceptance criteria, case IDs, exact commands, expected evidence and pass conditions. Keep the executable cases in the referenced suite and record its version or digest. |
| Active unit document directory | `submission-01.md`, owned by the development agent. Record the contract version and digest, exact candidate commit, affected interfaces, development checks and known limitations. If the user requests no commits, use the base, complete patch or snapshot digest and reconstruction steps, including relevant new files. |
| Active unit document directory | `evaluation-01.md`, owned by the evaluation agent. Record the exact candidate, contract and suite versions, environment, commands, per-case results and evidence, findings and overall `PASS`, `FAIL` or `BLOCKED`. |
| Task directory (main agent only) | `.local/dispatch-state.jsonl`, maintained by the main agent. Append per-unit Session IDs, phase, document paths and confirmed versions, latest submission and report, and the accepted candidate or blocker. |

## User review before dispatch

In every review request, the main agent lists the actual path, version, and changes to review for each document. Include every file in a batch and repeat the current paths on each resubmission. Link directly to the files when supported. Each child sends the main agent its drafts and revisions with the actual paths and versions. Relay feedback through the local handoff, and resume the author in the same role and phase to refine the draft as needed. Submit each revision for review until the user explicitly confirms the exact version.

Record the confirmation in the dispatch state and use that version in the next handoff. While review is pending, keep the workflow at the current phase. Silence, elapsed time, or an agent's verdict provides no user confirmation. A confirmed evaluation report keeps its recorded verdict.

## Unit sequence

1. The main agent pins the current baseline in the unit SPEC and gets user confirmation of the plan and unit documents before starting a fresh evaluation Session. The evaluation agent writes the contract and normal and abnormal cases. The main agent presents them for review and records the confirmed contract and case versions before implementation.
2. The main agent starts a fresh development Session with the user-confirmed unit SPEC and frozen contract. The developer implements the candidate and writes a numbered submission. The main agent presents the submission to the user before dispatching evaluation.
3. After the user confirms the submission, the main agent resumes the original evaluation Session with its path. That Session evaluates the exact candidate and writes the corresponding report for user review. `PASS` requires evidence for all mandatory cases. A confirmed failure of a mandatory case is `FAIL`. If the evaluation cannot complete because required authorization, evidence or tooling is unavailable and no case has been confirmed to fail, record `BLOCKED`.
4. On `FAIL`, resume the original development Session with the user-confirmed report. After repair and user confirmation of the new submission, resume the original evaluation Session. Repeat the review and repair loop until the exact candidate receives `PASS` and the user confirms that report. Resolve external blockers before continuing from `BLOCKED`. Use the accepted result as the next unit's baseline. Evaluate any subsequent change to an accepted candidate again.

Preserve prior failures and reports. If a required Session is lost or its isolation is broken, pause the unit and record the blocker. Any restart of the unit starts both roles afresh from an agreed baseline.

## Handle iteration feedback in the main Session

In evaluation-driven mode, user requests for revisions or iterations in the main Session follow the same workflow. This applies during development, during acceptance, and after acceptance. Pause affected implementation while the evaluation review is pending.

1. Record the feedback and affected scope in the task directory. Update the plan and unit SPEC where needed, obtain user confirmation, then send the inputs to the evaluator. For the active unit, resume its evaluation Session. For a follow-up to a closed unit, use the accepted candidate as the baseline of a new unit with fresh evaluation and development Sessions in the usual order.
2. **Review the evaluation plan first.** The evaluator checks whether the acceptance criteria, normal and abnormal cases, pass conditions, and evidence still cover the change. If updates are needed, version the contract and affected cases and record why. If the existing plan covers the change, record the version to reuse and the reason. Store the review in the active unit document directory. The main agent obtains user confirmation of the review outcome and any revised documents, then records the contract and case versions for the iteration.
3. Start or resume development after the user confirms the evaluation review. The developer implements against the confirmed SPEC and evaluation plan and submits a new candidate. After the user confirms the submission, the evaluation Session independently evaluates that exact candidate. Delivery follows a new `PASS` and user confirmation of the evaluation report. Preserve prior contracts, submissions, and reports.

## Dispatch prompts and Codex operation

Keep dispatch prompts limited to the unit ID, phase, role guide and local input and output paths. For the next workflow step, supply the user-confirmed input versions. Use the following forms with actual paths and round numbers. Use one guide language per role.

- **Start evaluation.** “Unit `<unit-id>`, evaluation agent, contract design. Load `docs/agent-guides/evaluation-agent.md`. Read `<unit-dir>/unit-spec.md` and write `<unit-dir>/evaluation-contract-v1.md` and its normal and abnormal cases.”
- **Start development.** “Unit `<unit-id>`, development agent, implementation. Load `docs/agent-guides/development-agent.md`. Read the unit SPEC and evaluation contract under `<unit-dir>`, then write `<unit-dir>/submission-01.md`.”
- **Resume evaluation.** “Unit `<unit-id>`, evaluation agent, acceptance. Use `docs/agent-guides/evaluation-agent.md` and the unit's contract and cases. Read `<unit-dir>/submission-<round>.md` and write `<unit-dir>/evaluation-<round>.md`.”
- **Resume development.** “Unit `<unit-id>`, development agent, repair. Use `docs/agent-guides/development-agent.md`, the unit SPEC and contract. Repair the findings in `<unit-dir>/evaluation-<round>.md` and write the next numbered submission under `<unit-dir>`.”

`<unit-dir>` and `UNIT_DIR` both refer to the active unit document directory. Provide exact permitted input and output paths on dispatch.

For automatic dispatch, verify that the host supports fresh root Sessions, persistent role-specific resume, memory controls and completion monitoring. On a supporting Codex CLI, configure the main Session with Memories enabled and allowed to use and generate memories. The interactive example below enables the feature for the main Session at startup. For child Sessions, prepare the role worktrees separately, use absolute paths and record each new thread ID from JSON events. Supply the same role worktree, unit directory and memory settings on resume. Use persistent child Sessions so their own context can continue. Check workspace configuration, connectors and filesystem permissions for the isolation rules above. [Codex CLI commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli) · [Codex memory configuration](https://learn.chatgpt.com/docs/config-file/config-reference)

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

If automatic dispatch is unavailable, keep the main Session as coordinator and ask the user to open two new child Sessions for the current unit with Memories disabled. Start the evaluator first, then start development after the contract is frozen. Give the user the role prompts and handoff paths. Return each later prompt to the same role Session. Open a new pair for the next unit. Keep the active unit pending if the required isolation or continuity cannot be maintained.
