# Evaluation-driven task documents

The main agent creates `docs/evaluation-driven/<task-id>/` when starting a task in evaluation-driven mode. Use a unique task ID. Keep the request, decisions, and plan at the task root.

For a single-unit task, keep its working documents at the task root. For a task with multiple units, create one `<unit-id>/` directly under the task root for each unit. Keep each unit's specification, evaluation contract and case documents, implementation notes, submissions, and evaluation reports in that unit's directory.

```text
docs/evaluation-driven/
  <task-id>/
    request.md
    plan.md
    .local/
      dispatch-state.jsonl
      worktrees/<unit-id>/
    <unit-id>/                    # Multiple-unit tasks
      unit-spec.md
      evaluation-contract-v1.md
      submission-01.md
      evaluation-01.md
```

The main agent keeps Session IDs and dispatch state in the task's Git-ignored `.local/` directory. Place each unit's `development/` and `evaluation/` worktrees under `.local/worktrees/<unit-id>/`. Keep local verification output in the corresponding worktree. Share only the unit documents named in the handoff. Keep test code and fixtures at their approved source paths and link them from the unit documents. Record safe evidence and follow the repository rules for private data.

See the [shared workflow](../agent-guides/independent-evaluation.md) for file ownership, versioning, user review, and dispatch.
