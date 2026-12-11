# Runtime data and security

[中文](runtime-data-zh.md) · [Entry](../../AGENTS.md)

Read for paths, persistence, encryption, transaction recovery, purge, or local maintenance changes.

## Source and runtime separation

Version source, tests, platform specifications, and development resources. Runtime state defaults to `~/.health-weave/record/`, overridden by `--runtime-dir`. Relative `--output-dir` paths resolve under that root. `data/` holds databases and archives; `output/` holds reports and other products. Local synthetic demos may use ignored `.runtime/`.

Never use source/package directories as runtime/output locations or include runtime directories in distributions. Templates are bundled resources; generated results belong in output. Editable installation generates ignored `health_weave.egg-info/`; keep required metadata locally while using that installation. Remove obsolete build artifacts rather than versioning them.

`data/output-roots.json` tracks output locations across restarts and changes to `--output-dir`. Preserve that index so cleanup can find registered products. Separately copied reports are outside that registry.

## Protection and authorization

The default key store is system keyring, using the `health-weave` service and runtime namespace. Missing keys must fail safely. Only synthetic demos may use `demo_keys=True` or `--demo-keys`; `demo` enables file keys automatically. Never use demo keys with real sources.

Raw archives encrypt exact bytes and acquisition context and publish atomically. Store channel authorization and credentials separately from channel health data. Protect payloads, upstream identities, cursors, and receipt context, keeping only necessary indexes. The core unified database and local reports rely on private file permissions and disk protection. If evidence or state exists, fail explicitly when the original key is unavailable.

Real health content, secrets, tokens, keys, databases, private reports, and runtime configuration must not enter Git, ordinary logs, fixtures, or release packages. Real authorization and synchronization require separate user authorization. Tests use temporary stores and key doubles, not machine credentials.

## Transaction and recovery invariants

Use two transactions: Link atomically commits channel revisions/current heads, page evidence/receipts and outbox; Engine atomically commits source heads, unified records, indexed associations, lineage, withdrawals and integration receipts, then acknowledges outbox. Do not assume a distributed transaction between stores. Channel failure cannot advance collection; mapping/core failure preserves channel data and pending work without advancing integration.

Track contiguous collection and integration independently per owner/connection/resource/window kind/timezone. Advance collected coverage only after a verified terminal page chain; advance integrated coverage after all referenced revisions are acknowledged. Empty successful slices count as checked, disjoint ranges retain gaps, and snapshots claim no history.

Serialize commits with the runtime file lock (`fcntl` on macOS/Linux) and SQLite transactions, with a per-connection run lease. Keep HTTP/backoff outside the write lock; recheck connection status before publishing. Recovery re-ingests authenticated orphan archives, reconstructs complete slice manifests, reads bounded pending chunks and skips committed core receipts before acknowledgment. Incomplete chains remain incomplete, independent resources remain recoverable, and interrupted jobs are not reported as successful.

Offline reintegration reads current committed channel heads with the configured integrator; missing evidence or keys must preserve the prior result. Do not silently reinterpret old facts after a mapping change. Source revision, deletion, and stable-ID requirements are in [source integration](source-integration.md). Publication and cache consistency are in [applications](applications.md).

## Deletion and test maintenance

Connection purge blocks further collection/replay, removes its channel heads/revisions/receipts/outbox/coverage and unified records, associations and receipts, clears related archived evidence and withdrawn records, and clears the target owner's outputs at registered output roots. Failed file cleanup remains recoverable. Other owners must remain unaffected. A minimal suppression record prevents the old source from being rebound.

Cleanup may resume for a purging connection without decrypting payloads; owner checks and suppression still apply. Read-only channel pending/coverage after cleanup is empty, while acquisition/replay remains fenced.

Health purge preserves authorization and keys. Platform disconnection, grant revocation, credential destruction, and whole-account deletion have separate scopes. SQLite pages, backups, and separately copied reports fall outside local physical erasure.

The repository-only [reset helper](../../tests/README.md) previews explicitly selected local test-state cleanup. It is distinct from public purge and remote revocation. Stop clients and callback processes before applying a reset, inspect the preview, and use only the intended disposable test runtime. Default-path cleanup is not part of routine validation.

Check dependencies among unified records, channel data, authorization, and outputs before a selective reset. When retaining channel data for offline recovery, requeue channel work before clearing unified records, associations, and receipts in a separate core transaction. Reject active writer or sync leases, unknown schemas, and unsafe paths before applying changes. If cleanup fails, resolve the cause and rerun the same targets. See the [maintenance instructions](../../tests/README.md#reset-a-disposable-local-test-runtime) for supported options.

See [runtime capabilities](../design/runtime.md) for exact implemented storage behavior and remaining limits, including retention, migrations, mapping upgrades, and replay.
