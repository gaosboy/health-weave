# Tests and local maintenance tools

All suites use synthetic data, platform doubles, and temporary directories. Run from the repository root using the project `.venv/`:

```sh
.venv/bin/python -m unittest discover -s tests
# Example focused suite:
.venv/bin/python -m unittest discover -s tests -p 'test_pipeline.py'
```

| Files | Coverage / purpose |
| --- | --- |
| [apple_health_client.py](apple_health_client.py), `test_apple_health.py` | Run `PYTHONPATH="$PWD" .venv/bin/python tests/apple_health_client.py` for [synthetic loopback pairing and upload](../docs/apple-health-api/README.md). Regressions cover recovery, mapping and mixed sync. |
| `test_language.py`, `test_boundaries.py`, `test_components.py` | Health validation, layer imports, component contracts and replacement |
| `test_archive.py`, `test_pipeline.py` | Evidence protection, owner scope, sync/integration, revisions, deletion, rollback, recovery, and idempotency |
| `test_dashboard_export.py` | Legacy paging, offline journal encoding and signal dates |
| `test_applications.py` | Public application entry points, analysis snapshots, cache/publication, and CLI behavior |
| `test_oura.py`, `test_oura_servers.py`, `test_oura_transport.py` | Authorization store/flow, server and scope compatibility, transport and safe errors |
| `test_oura_cli.py`, `test_oura_interaction.py` | Terminal/callback interactions, input handling, cancellation, and shutdown |
| `test_oura_channel.py` | All 19 snapshot resource model shapes, nested/unknown preservation, encrypted immutable revisions, owner/key/purge fences, outbox, cursor/page receipts, contiguous separate coverage and offline slice reconstruction |
| `test_oura_collection.py`, `test_oura_refresh.py` | Serial resources/slices/pages, exact-byte evidence, bounded transport/retry/splitting, cursor cycles, snapshot semantics, endpoint permission checks and durable single-use refresh |
| `test_oura_mapping.py` | Typed entities and resource projections, zero/null/missing, signed physiology, and method/cycle/category/origin distinctions informed by Oura/WHOOP/HealthKit |
| `test_oura_sync.py`, `test_oura_sync_cli.py` | Channel integration, associations, overwrite and rollback, offline reintegration, owner isolation, live and interrupted job recovery, purge, range/full/incremental planning, and command output |
| `test_sync_progress.py` | Human and JSON output, mixed page outcomes, serial attempt/page events, retries/splits, acknowledgment and coverage, archive authentication counts and writer lock boundaries, observer isolation, cancellation, and payload redaction |
| `test_shared_resources.py`, `test_skill_packaging.py` | Shared guides/assets, wheel resources, and consumer Skill artifacts |
| `test_reset_runtime.py` | Cleanup selection, affected/preserved state, and path guards |
| [reset_runtime.py](reset_runtime.py) | Repository-only maintenance helper; not a test suite or consumer command |

The synthetic resting-heart-rate demo/analyzer remains separate from the typed Oura channel integration suites. WHOOP/HealthKit cases validate model distinctions and do not implement or test real connectors. Framework tests do not validate real OAuth, real platform pagination/token rotation, all keyring backends, or complete deletion. Use the [verification guide](../docs/agent-guides/verification.md) for installation, demo, specification, documentation, and release checks.

Channel regression assertions distinguish three kinds of outcomes:

- **Jobs.** Read public job state during recovery as well as after it. The process-exit test holds a multi-connection job open before it takes any connection lease, then terminates the worker without running its cleanup.
- **Pages.** Assert the resource's collection and integration statuses separately. The mixed-outcome case checks an acknowledged page, a pending page and a later request denial in the same run, including their effects on errors, progress, coverage and queryable records.
- **Evidence.** Count authenticated reads per archive and business decodes during offline recovery. Check that committed receipts skip repeated decoding, orphan pages still reconstruct coverage and a corrupt archive still produces an integrity error.

## Reset a disposable local test runtime

The helper previews changes by default. Stop clients and OAuth callback processes before applying cleanup. Always inspect the preview and target path; omitting `--runtime-dir` selects `~/.health-weave/record/`.

```sh
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all
# Only after reviewing the intended test-state cleanup:
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all --apply
```

- `--oura-data`: clears the private Oura health database (including SQLite sidecars), `data/archive/oura/`, and Oura synchronization jobs. Keeps Accounts/default selection, core connections and their status, application credentials/authorization, keys, other sources’ archives and outputs. Existing Oura references in the unified model require combining with `--unified-data`.
- `--unified-data`: clears all unified health records, source associations/heads/receipts, synthetic Observation records, batches and jobs across **all Accounts and sources** in this runtime. Preserves Accounts/default selection, connections, policies, credentials, channel payloads and archives. Resets Oura acknowledgment flags so `health-weave recover` can rebuild offline using retained evidence and compatible mappers/keys. Data/coverage revisions advance to invalidate cached results. Reports remain until `--outputs` is selected.
- `--oura-auth`: clears Oura applications, sessions, tokens, bindings, and core connections; preserves Accounts/default selection, other sources, and reports. Existing channel/archive dependencies also require `--oura-data`; unified references require `--unified-data`.
- `--outputs`: clears registered output directories inside the runtime. Can combine with the selective data/auth targets.
- `--all`: used alone; clears runtime data, registered internal outputs, and `apps/`, including Accounts. Retains the writer lock inode.

For common workflows, preview first and add `--apply` only when the listed scope is intended:

```sh
# Reset the unified model while keeping all channel data for offline recovery.
.venv/bin/python tests/reset_runtime.py --unified-data
# Reset downloaded Oura data and the unified model; keep bindings for a fresh sync.
.venv/bin/python tests/reset_runtime.py --oura-data --unified-data
# Also reset Oura authorization and generated outputs for a fresh bind/sync test.
.venv/bin/python tests/reset_runtime.py --oura-data --unified-data --oura-auth --outputs
```

Selective targets execute in dependency order regardless of argument order. Every target is preflighted before mutation. A held writer lock or synchronization lease refuses cleanup; stop all clients first even when no lock is reported. Database/ancestor symlinks, hardlinked databases and unsupported schemas are refused; deleting a final archive/output symlink only unlinks it. Unknown channel outboxes block unified reset rather than silently stranding their records.

For unified reset, requeue Oura revisions before clearing the core database, in separate transactions: cross-file WAL commits are not treated as atomic. A failed core transaction leaves retained core data and replayable channel work; filesystem/combined-target cleanup can be partial. Resolve the cause and rerun the same targets before restarting clients. `--all` remains the explicit whole-runtime option. Neither preview nor execution needs decrypted payloads or platform requests.

Unrelated root files, external outputs, system-keyring keys, and platform grants are preserved. Damaged indexes leave unrecognized output locations untouched. Source/environment/home roots are rejected; symlinks are not followed for deletion. After partial filesystem failure, fix the cause and rerun the idempotent command. This tool does not revoke remote authorization or guarantee complete physical erasure.

Add a `CleanupTarget` with preview/execution functions in `TARGETS` plus affected/preserved-state cases in `test_reset_runtime.py` when extending cleanup. The helper is excluded from wheels and consumer Skill packages. Runtime and security guarantees are described in the [runtime data guide](../docs/agent-guides/runtime-data.md).

To replace the old core health schema, select both `--unified-data --oura-data`. The reset keeps Accounts, connections and authorization while discarding the old health tables.
