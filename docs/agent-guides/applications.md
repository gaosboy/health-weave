# Applications and reports

[中文](applications-zh.md) · [Entry](../../AGENTS.md)

Read for CLI/API/Skill operations, analyzers, reports, or consumer asset changes.

## Public operations

Application health reads and writes enter Engine through `core/toolchain/operations.py`. Do not directly access adapters, credentials, archives, or the health database. Explicit diagnostics also use public operations. `core/applications/commands.py` dispatches an explicit operation whitelist; API and Skill are trusted in-process entry points, not a remote authentication service.

Use English for CLI prompts, menus, progress, confirmations, and errors. Preserve user-entered names and data.

Keep caller and target owner separate in CLI arguments, requests, tasks, and results. `self` always resolves to the caller. A JSON `ok` value describes whether the call returned; sync jobs additionally have `succeeded` / `partial` / `failed` status and safe error codes. Never return raw platform errors or credential-bearing URLs.

The local authorization callback listener serves a separate purpose from the in-process API. Authorization interfaces use ToolChain and follow the credential boundaries in [source integration](source-integration.md).

Use `integration.related` to find associations by channel record ID or unified record ID. Read typed data through the health or device queries. Use `integration.reintegrate` for offline integration after a rule upgrade.

## Synchronization display

Human-readable sync interfaces send request progress to stderr and the final resource summary to stdout. Structured modes keep stdout parseable as JSON. Show collection and integration separately, including pending, not-run, and failed states. Use nonzero exits for partial and failed runs, and exit 130 for interruption where supported. Limit color to suitable TTYs and honor `NO_COLOR`, `TERM=dumb`, and redirection.

Subscribe through `ops.sync.run(progress=callback, ...)` using Language `SyncProgress` metadata. Display only safe resource/window/page/attempt/status/size/time/count fields. Do not print payloads, upstream IDs, tokens, request URLs, cursors, or raw exceptions. Engine/Link emit metadata; application code renders it. Ordinary observer/output failures must not alter synchronization or retry a request; callbacks run outside write locks. Link adapters opt into the optional collect progress keyword with `describe()["progress_events"]`; preserve older adapter signatures.

## Analysis and publication

Applications assemble analyzers and renderers in their own `plugins.py`; Engine does not run them. Components follow Language interfaces, declare contract/component versions, and are validated at assembly.

Analyzers consume a fixed public query snapshot for one owner and window. Result metadata must match the input account and revisions. Cache keys and report manifests preserve owner, input data/coverage revisions, component versions, and relevant parameters. Recheck revisions under the publication lock before atomically publishing; reject stale inputs and validate cached metadata and content hashes.

Reports and generated guides belong in runtime output, not source or bundled resources. Current reports are local HTML with a manifest; there is no automatic upload or sharing. For paths, cleanup registration, and privacy limits, read [runtime data](runtime-data.md).

## Shared resources and consumer instructions

Keep shared templates, offline guides, styles, and images at repository-root `resources/`, not under an application. Package required assets as `core.resources`; use the [resource index](../../resources/README.md) for existing files. Never put credentials, runtime configuration, databases, or private data there. Bilingual pages use the base filename for English and `-zh` before the extension for Chinese; default entries open English, with mutual language-switch links and shared assets.

When user-facing capabilities change, update both root README versions, runtime capability documentation, and `ops/skills/SKILL.md.template` as appropriate. Consumer instructions must describe implemented operations. Packaging and policy checks are in [delivery](delivery.md); application/component/resource tests are in the [test index](../../tests/README.md).
