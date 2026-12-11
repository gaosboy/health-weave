# Independent development and evaluation

[中文](independent-evaluation-zh.md) · [Entry](../../AGENTS.md)

Use this workflow for every new feature and every change to behavior, including bug fixes and behavior controlled by configuration. Use the ordinary [verification](verification.md) and [delivery](delivery.md) guides for pure documentation or formatting work. The workflow builds on the repository's verification and delivery rules.

## Roles and Session isolation

- **Evaluator.** Start the evaluation task before implementation. The evaluator derives acceptance criteria and cases from the original request and the repository baseline. It owns the evaluation contract, its test cases, and each evaluation report. It can write evaluation tests and fixtures in its own workspace. Production fixes belong to the developer.
- **Developer.** Read the original request and the frozen contract, implement the feature, run development checks and submit a concrete candidate. Make fixes in response to written evaluation reports and resubmit. The developer may schedule the evaluator's Session.
- **Coordinator, optional.** Prepare the handoff directory, start the appropriate Session, and track artifact readiness and candidate versions. The user can also coordinate the handoffs. A coordinator who develops follows the same developer boundaries. The evaluator alone records the acceptance verdict.

The developer and evaluator must start in **two independent Sessions with fresh conversation context**. Both can read the repository rules, the assigned source version and the local artifacts listed for their phase. Keep conversation histories, parent or peer summaries, tool traces, private notes and memories out of the other role's input. Disable automatic cross-session memory and context injection for both roles. Exchange information only through the designated local documents and the test or source artifacts they reference. Scheduling messages carry only the role, phase and handoff path. A new role in the same Session, a fork that carries another conversation or a launch that imports shared memories violates this rule. If isolation is lost, restart the affected role in a clean Session from the recorded artifacts before accepting its verdict.

## Local handoff documents

Use a dedicated directory such as `.runtime/dev-work/<task-id>/` and keep previous versions and rounds. The example directory is Git-ignored. Use synthetic data, platform doubles and temporary runtime stores as required by the repository. Record only safe evidence in these artifacts. Run approved real-platform checks separately under the repository's authorization rules.

| Document | Owner and required contents |
| --- | --- |
| `request.md` | User or coordinator. Preserve the original requirement, user constraints and any approved clarifications. Record the Git baseline and relevant in-scope starting changes. |
| `evaluation-contract-v1.md` | Evaluator. Record the contract version, scope and baseline, measurable acceptance criteria, case IDs, suite or fixture references, exact commands and pass conditions. Keep evaluator-authored executable cases with the contract or in a referenced evaluation workspace. Record the suite version or digest. |
| `submission-01.md` | Developer. Record the contract version and digest, exact candidate commit, paths or interfaces affected, implementation decisions, development checks and known limitations. If the user requests no commits, identify the candidate by base, complete patch or snapshot digest, and reproduction instructions, including relevant new files. |
| `evaluation-01.md` | Evaluator. Record the contract and suite versions, exact candidate tested, environment, commands, per-case observed results, evidence, expected versus actual behavior, and overall `PASS`, `FAIL`, or `BLOCKED`. For failures include a reproducible scenario and the unmet criterion. |

The original request and contract govern the feature. The evaluator freezes the contract and cases before implementation. If a requirement changes or a criterion needs correction, the evaluator issues a new version, records the reason and re-evaluates all affected cases. Scope changes follow the user's instructions. Keep each version and report so a failed case cannot disappear from the acceptance record.

## Required sequence

1. **Design the evaluation first.** Launch the evaluator Session on the agreed baseline. It analyzes the request, writes the contract and authors normal and abnormal cases before the developer changes production code. Write runnable cases wherever the behavior can be automated. For checks that require a person or unavailable environment, document the steps, expected evidence and prerequisites. Where possible, run new-behavior and defect-regression cases against the baseline and distinguish the expected behavior gap from a broken test setup.
2. **Implement from the agreed artifacts.** The developer reads the original request and frozen contract, implements through normal public entry points, and adds the implementation's own regression tests as needed. The developer leaves evaluator-owned criteria, tests and fixtures to the evaluator. Run the applicable repository checks and write the first submission.
3. **Evaluate the submitted version.** The evaluator reads the request, contract, cases and submission. Check the exact candidate in a separate checkout or a temporary copy reconstructed from the sealed snapshot. Run the contract checks and inspect outputs and persisted state. Development results may help reproduce a finding. The evaluator independently runs the required checks and writes its own report. All mandatory cases passing with evidence yields `PASS`. A confirmed violation of a mandatory criterion yields `FAIL`. Otherwise, missing authorization, tools, artifacts or required evidence yields `BLOCKED`.
4. **Repair and re-evaluate.** On `FAIL`, the developer reads the report, repairs the implementation, runs its checks and writes the next numbered submission. The evaluator repeats the contract evaluation on the new candidate, verifies previous failures and writes the next report. Resolve external blockers before continuing from `BLOCKED`. Deliver only the evaluated candidate with `PASS`, and cite the candidate and report in the delivery summary. A change to the candidate after `PASS` requires evaluation of the new version.

### What counts as an acceptance case

Give each case a requirement reference, prerequisites, inputs and fixture, entry point, steps, expected result and evidence to inspect. Use independently derived expectations. Check outputs, errors, durable state and side effects that the requirement promises.

Cover both normal and abnormal cases. Include applicable input errors and edge values, downstream refusals and timeouts, partial success, failures before and after durable commits, restart and duplicate replay, concurrency and owner isolation, and resource budgets. State why a material category is inapplicable where needed. For multistage workflows, combine failures with prior success and verify each stage separately. For concurrency and performance claims, use observable lock boundaries, operation counts or measured bounds appropriate to the contract.

## Automatic dispatch and manual fallback

Use automatic dispatch when the host can create separate root Sessions with fresh context and disabled cross-session memory, monitor completion, and pass role and phase instructions without importing the other role's conversation. Verify these capabilities on the available surface before starting. Persist all handoff results to disk. Resume a persistent Session by its explicit role-specific ID only, or start a fresh Session for that role using the existing documents.

On a supporting local Codex CLI, a coordinator can launch a fresh process for each role or phase as shown below. Set the absolute worktree, handoff directory and role prompt file before invoking it. The prompt contains the role, phase and document paths. Prepare Git worktrees separately. The ephemeral option controls session persistence, and the memory option controls Codex Memories. Check that workspace configuration and connectors also meet the isolation rules above. [Codex CLI commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli) · [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)

```sh
codex exec --ephemeral --ignore-user-config --disable memories --sandbox workspace-write \
  -C "$ROLE_WORKTREE" --add-dir "$HANDOFF_DIR" - < "$ROLE_PROMPT"
```

If the current surface cannot provide this isolation or automatic dispatch, ask the user to open **two separate new Sessions in the same repository** and turn off shared memory and context injection. Replace the directory and round placeholders below before pasting the prompts. Start Session A with the first prompt. After the contract is frozen, start Session B with the second prompt. After submission, use the third prompt in Session A or a fresh evaluator Session. Return to Session B for repairs.

- **Evaluation design.** “Act as the evaluator. Read AGENTS.md and `<handoff>/request.md`. Work from the recorded baseline. Write the evaluation contract and normal and abnormal cases before implementation. Save the artifacts under `<handoff>`.”
- **Development or repair.** “Act as the developer. Read `<handoff>/request.md`, the frozen evaluation contract and any latest evaluation report named in the handoff. Implement or repair the candidate and write `<handoff>/submission-<round>.md`.”
- **Independent acceptance.** “Act as the evaluator. Read the original request, frozen contract, cases and `<handoff>/submission-<round>.md`. Evaluate the exact candidate independently and save `<handoff>/evaluation-<round>.md`.”

The user or coordinator can pass the handoff path between Sessions and resume the loop from the written artifacts. Keep the task awaiting independent evaluation if an isolated Session cannot be arranged.
