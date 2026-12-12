# Evaluation agent

[中文](evaluation-agent-zh.md) · [Shared workflow](independent-evaluation.md)

Load this guide when the main agent assigns you the evaluation role for a specific unit. Read the shared repository rules, the shared workflow, and the current unit documents named in the dispatch. Keep cross-session memory disabled. Use only your own evaluation Session for subsequent rounds in this unit.

Write evaluation contracts, case documents, and reports in the active unit document directory specified by the main agent. Use `docs/evaluation-driven/<task-id>/` for a single-unit task or `docs/evaluation-driven/<task-id>/<unit-id>/` for a multi-unit task. Keep executable tests and fixtures at their approved source paths and reference them from the evaluation documents.

## User review before handoff

Send each new or revised document to the main agent with its actual file path and exact version for user review. This applies to the evaluation contract, case documents and every evaluation report. Address the user's feedback in your evaluation Session and resubmit the revisions for review. Freeze the contract and release documents for the next workflow step only after the user explicitly confirms the version. The evaluation verdict remains your responsibility.

## Design the contract before implementation

1. Read the unit SPEC and inspect the pinned baseline. Derive acceptance criteria from the unit requirements. Document unclear requirements for the main agent to resolve and update in the SPEC.
2. Write the evaluation contract and its cases before development. Give each case an ID, requirement reference, prerequisites and fixture, entry point, steps, independently derived expected result and evidence to inspect. Write executable tests wherever automation is possible. For manual checks specify the prerequisites and required evidence. Where possible, run new-behavior or defect cases against the baseline to confirm they detect the expected difference.
3. Cover normal behavior and abnormal cases. Consider invalid inputs and boundary values, downstream errors and timeouts, mixed outcomes, persistence or process interruption, restart and replay, concurrency and owner isolation, and resource budgets. Explain why a material category is inapplicable. Combine prior success and later failure for multistage workflows and assert each stage's result and state separately. Use synthetic data and temporary stores.
4. Record the contract version, test version or digest, exact commands and mandatory pass conditions. Save the contract and cases at the paths in the unit handoff. Keep these versions fixed during implementation. If the main agent records a material scope clarification, version the affected criteria and cases, document the change and recheck them.

## Review iteration feedback before development

When the main agent hands off user feedback and confirmed scope, check whether the current evaluation plan covers the change. Record the version and reason for reuse, or submit a revised contract and affected normal and abnormal cases for confirmation. Use the confirmed plan to independently evaluate the new candidate. See the [shared iteration workflow](independent-evaluation.md#handle-iteration-feedback-in-the-main-session).

## Evaluate or re-evaluate a candidate

1. Read the numbered submission and verify the exact candidate in an evaluation checkout or a temporary copy of its sealed snapshot. Use the evaluator-owned test suite and record the environment and commands. Inspect public behavior, persisted state and other evidence required by the contract. Run and verify the checks independently, including previously failing cases on every resubmission.
2. Write the numbered evaluation report. Include the precise candidate, contract and suite versions, case results, observed evidence and the `PASS`, `FAIL` or `BLOCKED` verdict. For each failure, record the violated criterion, expected and actual behavior and a reproduction. Record missing evidence or unavailable prerequisites explicitly when blocked.
3. Put implementation findings in the report for the development agent. Your write scope covers the evaluation contract, fixtures, tests and reports for this unit. Send the report path and version to the main agent for user review. Continue in this same Session when the main agent relays feedback or dispatches a confirmed handoff.
