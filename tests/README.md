# Tests and local maintenance tools

All suites use synthetic data, platform doubles, and temporary directories. Run from the repository root using the project `.venv/`:

```sh
.venv/bin/python -m unittest discover -s tests
# Example focused suite:
.venv/bin/python -m unittest discover -s tests -p 'test_pipeline.py'
```

| Files | Coverage / purpose |
| --- | --- |
| `test_language.py`, `test_boundaries.py`, `test_components.py` | Health validation, layer imports, component contracts and replacement |
| `test_archive.py`, `test_pipeline.py` | Evidence protection, owner scope, sync/integration, revisions, deletion, rollback, recovery, and idempotency |
| `test_applications.py` | Public application entry points, analysis snapshots, cache/publication, and CLI behavior |
| `test_oura.py`, `test_oura_servers.py`, `test_oura_transport.py` | Authorization store/flow, server and scope compatibility, transport and safe errors |
| `test_oura_cli.py`, `test_oura_interaction.py` | Terminal/callback interactions, input handling, cancellation, and shutdown |
| `test_oura_channel.py` | All 19 snapshot resource model shapes, nested/unknown preservation, encrypted immutable revisions, owner/key/purge fences, outbox, cursor/page receipts, contiguous separate coverage and offline slice reconstruction |
| `test_oura_collection.py`, `test_oura_refresh.py` | Serial resources/slices/pages, exact-byte evidence, bounded transport/retry/splitting, cursor cycles, snapshot semantics, endpoint permission checks and durable single-use refresh |
| `test_oura_mapping.py` | Typed entities and resource projections, zero/null/missing, signed physiology, method/cycle/category/origin distinctions informed by Oura/WHOOP/HealthKit, and conservative Merge semantics |
| `test_oura_sync.py`, `test_oura_sync_cli.py` | ToolChain channel-to-unified flow, owner/actor scope, durable failure/recovery, separate progress, range/full/incremental planning, purge, JSON/exit behavior and installed command surface |
| `test_sync_progress.py` | Human Oura sync output, structured opt-in, serial attempt/page events, retries/splits, committed-page ordering, observer/output isolation, colors, cancellation, and payload/cursor redaction |
| `test_shared_resources.py`, `test_skill_packaging.py` | Shared guides/assets, wheel resources, and consumer Skill artifacts |
| `test_reset_runtime.py` | Cleanup selection, affected/preserved state, and path guards |
| [reset_runtime.py](reset_runtime.py) | Repository-only maintenance helper; not a test suite or consumer command |

The synthetic resting-heart-rate demo/analyzer remains separate from the typed Oura channel integration suites. WHOOP/HealthKit cases validate model distinctions and do not implement or test real connectors. Framework tests do not validate real OAuth, real platform pagination/token rotation, all keyring backends, or complete deletion. Use the [verification guide](../docs/agent-guides/verification.md) for installation, demo, specification, documentation, and release checks.

## Reset a disposable local test runtime

The helper previews changes by default. Stop clients and OAuth callback processes before applying cleanup. Always inspect the preview and target path; omitting `--runtime-dir` selects `~/.health-weave/record/`.

```sh
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all
# Only after reviewing the intended test-state cleanup:
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all --apply
```

- `--oura-auth`: clears Oura applications, sessions, tokens, bindings, and core connections; preserves Accounts, default selection, other sources, and reports. Refuses Oura health-processing dependencies.
- `--outputs`: clears registered output directories inside the runtime. Can combine with `--oura-auth`.
- `--all`: used alone; clears runtime data, registered internal outputs, and `apps/`, including Accounts. Retains the writer lock inode.

Unrelated root files, external outputs, system-keyring keys, and platform grants are preserved. Damaged indexes leave unrecognized output locations untouched. Source/environment/home roots are rejected; symlinks are not followed for deletion. After partial filesystem failure, fix the cause and rerun the idempotent command. This tool does not revoke remote authorization or guarantee complete physical erasure.

Add a `CleanupTarget` with preview/execution functions in `TARGETS` plus affected/preserved-state cases in `test_reset_runtime.py` when extending cleanup. The helper is excluded from wheels and consumer Skill packages. Runtime and security guarantees are described in the [runtime data guide](../docs/agent-guides/runtime-data.md).
