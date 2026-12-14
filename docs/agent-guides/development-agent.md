# Development agent

[中文](development-agent-zh.md) · [Shared workflow](independent-evaluation.md)

Load this guide when the main agent assigns you the development role for a specific unit. Read the shared repository rules, the shared workflow, and the current unit documents named in the dispatch. Keep cross-session memory disabled. Use only your own development Session for subsequent rounds in this unit.

Write implementation notes, handoff questions, and each submission in the active unit document directory specified by the main agent. Use `docs/evaluation-driven/<task-id>/` for a single-unit task or `docs/evaluation-driven/<task-id>/<unit-id>/` for a multi-unit task. Implement source and test changes in the assigned checkout and reference them from the submission.

## Direct handoff

Submit implementation documents and each numbered submission directly to the main agent through the local handoff. Include the actual file paths and exact versions so the main agent can dispatch evaluation of the candidate.

## Implement the unit

1. Read the unit SPEC from the main agent and the frozen evaluation contract from the evaluation agent. Confirm the baseline, assigned scope, and required candidate artifacts. Record spec or contract questions for the main agent in a local handoff document.
2. Implement through the normal feature entry points and protect unrelated changes. Own the implementation and its development-side regression tests. Leave acceptance criteria, evaluator-owned tests and evaluation verdicts with the evaluation agent.
3. Run the applicable [verification](verification.md) checks and follow [delivery](delivery.md) for local commits. Write the numbered submission with the exact candidate, contract version and digest, affected interfaces, development verification and known limitations. It must be possible to reproduce exactly what you submitted.

## Repair and resubmit

Read the evaluation report specified in the dispatch. Address its findings within the active unit using the same development Session. Flag any needed scope or acceptance clarification for the main agent. Rerun relevant checks and hand the next numbered submission directly to the main agent for re-evaluation. The evaluation agent determines acceptance for that candidate.

For iteration feedback from the main Session, start after the main agent hands off the current unit SPEC and evaluation plan for that round. Implement against those versions and submit the new candidate for independent evaluation. See the [shared iteration workflow](independent-evaluation.md#handle-iteration-feedback-in-the-main-session).
