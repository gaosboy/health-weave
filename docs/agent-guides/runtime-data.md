# Runtime data and security

[中文](runtime-data-zh.md) · [Entry](../../AGENTS.md)

Read for paths, persistence, encryption, transaction recovery, purge, or local maintenance changes.

## Source and runtime separation

Version source, tests, platform specifications, and development resources. Runtime state defaults to `~/.health-weave/record/`, overridden by `--runtime-dir`. Relative `--output-dir` paths resolve under that root. `data/` holds databases and archives; `output/` holds reports and other products. Local synthetic demos may use ignored `.runtime/`.

Never use source/package directories as runtime/output locations or include runtime directories in distributions. Templates are bundled resources; generated results belong in output. Editable installation generates ignored `health_weave.egg-info/`; keep required metadata locally while using that installation. Remove obsolete build artifacts rather than versioning them.

`data/output-roots.json` tracks output locations across restarts and changes to `--output-dir`. Preserve that index so cleanup can find registered products. Separately copied reports are outside that registry.

## Protection and authorization

The default key store is system keyring, using the `health-weave` service and runtime namespace. Missing keys must fail safely. Only synthetic demos may use `demo_keys=True` or `--demo-keys`; `demo` enables file keys automatically. Never use demo keys with real sources.

Raw archives encrypt exact bytes and acquisition context (owner, connection, resource, operation/slice/page, windows, sequence, time and hash) and publish atomically. Oura separates `data/providers/oura/auth.sqlite3` (encrypted credentials/tokens) from `health.sqlite3` (typed channel revisions, heads, page receipts, coverage and mapping outbox). Channel payloads, upstream identities, cursors and receipt contexts are encrypted with the connection key. Minimal owner/connection/resource indexes, hashes, sequence/range metadata remain plaintext. Core unified SQLite and reports are not encrypted; they rely on private file permissions and disk protection. Existing evidence/state must never cause a missing key to be replaced; sequenced acquisitions require the preallocated key even before the first archive. Demo keys beside archives demonstrate the pipeline, not independent key protection.

Real health content, secrets, tokens, keys, databases, private reports, and runtime configuration must not enter Git, ordinary logs, fixtures, or release packages. Real authorization and synchronization require separate user authorization. Tests use temporary stores and key doubles, not machine credentials.

## Transaction and recovery invariants

Use two transactions: Link atomically commits channel revisions/current heads, page evidence/receipts and outbox; Engine atomically commits source heads, unified records, indexed associations, lineage, withdrawals and integration receipts, then acknowledges outbox. Do not assume a distributed transaction between stores. Channel failure cannot advance collection; mapping/core failure preserves channel data and pending work without advancing integration.

Track contiguous collection and integration independently per owner/connection/resource/window kind/timezone. Advance collected coverage only after a verified terminal page chain; advance integrated coverage after all referenced revisions are acknowledged. Empty successful slices count as checked, disjoint ranges retain gaps, and snapshots claim no history.

Serialize commits with the runtime file lock (`fcntl` on macOS/Linux) and SQLite transactions, with a per-connection run lease. Keep HTTP/backoff outside the write lock; recheck connection status before publishing. Recovery re-ingests authenticated orphan archives, reconstructs complete slice manifests, reads bounded pending chunks and skips committed core receipts before acknowledgment. Incomplete chains remain incomplete, independent resources remain recoverable, and interrupted jobs are not reported as successful.

Offline reintegration reads current committed channel heads with the configured integrator; missing evidence or keys must preserve the prior result. Do not silently reinterpret old facts after a mapping change. Source revision, deletion, and stable-ID requirements are in [source integration](source-integration.md). Publication and cache consistency are in [applications](applications.md).

## Deletion and test maintenance

Connection purge blocks further collection/replay, removes its channel heads/revisions/receipts/outbox/coverage and unified records, associations and receipts, clears related archived evidence and withdrawn records, and clears the target owner's outputs at registered output roots. Failed file cleanup remains recoverable. Other owners must remain unaffected. A minimal suppression record prevents the old source from being rebound.

Cleanup may resume for a purging connection without decrypting payloads; owner checks and suppression still apply. Read-only channel pending/coverage after cleanup is empty, while acquisition/replay remains fenced.

Purge is not full platform disconnection, grant revocation, credential/key destruction, or guaranteed physical erasure. It retains synthetic binding records and keys; SQLite pages, backups, and separately copied reports are outside its guarantee. Oura authorization is not deleted by health purge. Whole-account deletion is not implemented.

The repository-only [reset helper](../../tests/README.md) previews explicitly selected local test-state cleanup. It is distinct from public purge and remote revocation. Stop clients and callback processes before applying a reset, inspect the preview, and use only the intended disposable test runtime. Default-path cleanup is not part of routine validation.

The helper’s `--oura-data` clears Oura channel state, raw archives and sync jobs while keeping Accounts/authorization; existing unified references require `--unified-data`. The latter clears unified health records, associations, receipts and jobs across all owners/sources in the runtime, keeping raw channel payloads, archives, connections, policies and credentials. Requeue Oura acknowledgment flags first, then clear core in a separate transaction so offline recovery remains possible; never assume cross-file WAL atomicity or leave acknowledged channel data without rebuildable core projections. Authorization reset with channel dependencies requires channel cleanup too; outputs require `--outputs`. Preflight all targets, reject active writer/sync leases, unknown channel outboxes/schemas and unsafe database paths. Resolve failures and rerun the same targets before restarting clients. Maintenance does not decrypt payloads, request platform data or remove system keys.

See [runtime capabilities](../design/runtime.md) for exact implemented storage behavior and remaining limits, including retention, migrations, mapping upgrades, and replay.
