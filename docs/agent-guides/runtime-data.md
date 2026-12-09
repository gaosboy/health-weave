# Runtime data and security

[中文](runtime-data-zh.md) · [Entry](../../AGENTS.md)

Read for paths, persistence, encryption, transaction recovery, purge, or local maintenance changes.

## Source and runtime separation

Version source, tests, platform specifications, and development resources. Runtime state defaults to `~/.health-weave/record/`, overridden by `--runtime-dir`. Relative `--output-dir` paths resolve under that root. `data/` holds databases and archives; `output/` holds reports and other products. Local synthetic demos may use ignored `.runtime/`.

Never use source/package directories as runtime/output locations or include runtime directories in distributions. Templates are bundled resources; generated results belong in output. Editable installation generates ignored `health_weave.egg-info/`; keep required metadata locally while using that installation. Remove obsolete build artifacts rather than versioning them.

`data/output-roots.json` tracks output locations across restarts and changes to `--output-dir`. Preserve that index so cleanup can find registered products. Separately copied reports are outside that registry.

## Protection and authorization

The default key store is system keyring, using the `health-weave` service and runtime namespace. Missing keys must fail safely. Only synthetic demos may use `demo_keys=True` or `--demo-keys`; `demo` enables file keys automatically. Never use demo keys with real sources.

Raw archives are encrypted and atomically written with owner, connection, acquisition time, and content hash. Oura's independent authorization store encrypts credentials and tokens. Core SQLite and reports are not encrypted; they rely on local permissions and disk protection. Demo keys beside archives demonstrate the pipeline, not independent key protection.

Real health content, secrets, tokens, keys, databases, private reports, and runtime configuration must not enter Git, ordinary logs, fixtures, or release packages. Real authorization and synchronization require separate user authorization. Tests use temporary stores and key doubles, not machine credentials.

## Transaction and recovery invariants

Commit source heads, live data, lineage, and applied-batch receipts atomically. Serialize writes with the runtime file lock (currently `fcntl` on macOS/Linux). Preserve raw evidence on mapping or commit failure and do not advance failed batches' effective heads. Recovery registers already archived batches, skips applied receipts, and allows independent batches to continue. Interrupted jobs remain distinguishable from successful jobs, and recovery records the new caller.

Rebuilds require matching evidence hashes and compatible mappers/versions; missing evidence or keys must preserve the prior result. Do not silently reinterpret old facts after a mapping change. Source revision, deletion, and stable-ID requirements are in [source integration](source-integration.md). Publication and cache consistency are in [applications](applications.md).

## Deletion and test maintenance

Connection purge blocks further collection/replay, removes its source heads and receipts, reintegrates surviving sources, clears related archived evidence and withdrawn records, and clears the target owner's outputs at registered output roots. Failed file cleanup remains recoverable. Other owners must remain unaffected. A minimal suppression record prevents the old source from being rebound.

Purge is not full platform disconnection, grant revocation, credential/key destruction, or guaranteed physical erasure. It retains synthetic binding records and keys; SQLite pages, backups, and separately copied reports are outside its guarantee. Oura authorization is not deleted by health purge. Whole-account deletion is not implemented.

The repository-only [reset helper](../../tests/README.md) previews explicitly selected local test-state cleanup. It is distinct from public purge and remote revocation. Stop clients and callback processes before applying a reset, inspect the preview, and use only the intended disposable test runtime. Default-path cleanup is not part of routine validation.

See [runtime capabilities](../design/runtime.md) for exact implemented storage behavior and remaining limits, including retention, migrations, mapping upgrades, and replay.
