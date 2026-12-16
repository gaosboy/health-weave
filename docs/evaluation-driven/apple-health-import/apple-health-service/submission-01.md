# Apple Health service submission 01

Development handoff for independent evaluation. Unit directory `/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/apple-health-service`. Source checkout `/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/.local/worktrees/apple-health-service/development`.

## Candidate

| Object | Git ID |
| --- | --- |
| Parent | `47ee3043bed0a1a40df9ea87c9274a40660b4aaf` |
| Tree | `d2938516b99473a83f4559571c0ea4f36f648a8a` |
| Commit | `00a21f98eed1a64718fdd0119eb2285e1930156a` |

Git denied creation of the shared worktree index.lock. HEAD remains at the parent, with source edits preserved and the real index untouched. I used a private index and object directory under /private/tmp, with the common objects as read-only alternates. The [full-index binary patch](submission-01.patch) and [raw commit payload](submission-01.commit) in this directory reproduce all 24 candidate files. I verified a second index rebuilt from the patch, the tree, raw commit ID, whitespace check and agreement with the checkout. No frozen test was changed or staged.

| File | Version | SHA-256 |
| --- | --- | --- |
| submission-01.patch | 01 | `3c353ef60c959cba077b1c526e8c2225f14b8f39ffecddac8577c3e2dccb3d9e` |
| submission-01.commit | 01 | `23f25152056137c7d8c533e4a836186cefe1d4a68934c035dc1698983321488c` |
| unit-spec.md | 3.1 | `512bbbe8fc803b48598289d9147602c23460824d9ed964e904e483f3dce9f637` |
| api-contract.md | 2 | `ddca3d630b3883180c4a2194b31a5d8bd05ce8aae2be2f7a86484829f3cd26dd` |
| evaluation-contract-v1.md | 1 | `8eb5d2c99df3f635e50581e3905cfa203a43ae8331a787037a2a456b2d29dba0` |
| evaluation-cases-v1.md | 1 | `a312b666edfc3afb098ba60dd68912cda8b0c4996c644d7ef7240cd68266bc94` |

For authorized sealing in a repository containing the parent, verify the SHA-256 values above and run the following with UNIT_DIR set to this directory. This writes objects without moving any ref or touching the working tree.

```sh
set -eu
scratch=$(mktemp -d)
export GIT_INDEX_FILE="$scratch/index"
git read-tree 47ee3043bed0a1a40df9ea87c9274a40660b4aaf
git apply --cached --binary "$UNIT_DIR/submission-01.patch"
test "$(git write-tree)" = d2938516b99473a83f4559571c0ea4f36f648a8a
test "$(git hash-object -w -t commit "$UNIT_DIR/submission-01.commit")" = 00a21f98eed1a64718fdd0119eb2285e1930156a
git diff --cached --exit-code 00a21f98eed1a64718fdd0119eb2285e1930156a
```

## Interfaces and inspection

- The normal CLI calls ToolChain `ops.serve_receiver('apple_health', ...)`. Engine binds the caller and Owner and enforces leases and active checks. Link owns HTTP v1, bearer lifetime, pairing, raw evidence and channel schema apple-health-1. AppleHealthIntegrator apple-health-1.0 uses the existing typed projections, profile, sleep, association and receipt machinery. Sync reports push_only alongside pull results. No Oura projection changes.
- The frozen launcher works unchanged with its default arguments and part fields. No AH_* overrides needed. Run `"$P" tests/apple_health_client.py` for independent CLI launch, synthetic identity and in-memory keys. Its serve(runtime, actor) context manager yields (port, token). No token or record contents are printed.
- See candidate `docs/apple-health-api/README.md`, especially Native examples, for D inputs covering every family, both Move modes, characteristic states, series, explicit in_bed_uuid, pressure pairs, time, report_day, snapshot and anchor. Executable examples in `tests/test_apple_health.py`. Native resources are indexed as kind.type_identifier. Revisions expose the full original record via payload. Use `runtime.engine.links['apple_health'].channel_store()` only for inspection. Methods include current(conn, after=0, limit=1), pending, pending_count, coverage_entries and receipt. Inspect authenticated bytes and acquisition context via runtime.archive.read_evidence(batch, conn).
- Under data/providers/apple_health, pairing.sqlite3 holds encrypted identities and equality hashes. health.sqlite3 stores bindings (active flag, Owner, sequence and predecessor), streams (encrypted scope, state and next ordinal), parts, pages, page_revisions, heads and revisions (acknowledged=0 is pending). Composite foreign keys bind work to the connection. Store.db(conn) yields (db, cipher). Decrypt streams.scope to read the resource and selection including visibility. Completed streams define coverage separately, with no implied bridge across gaps. Purge suppresses a binding and preserves pairing and key state.
- Fault boundaries are Store.acquire, Store.ingest, SQLite insertion into pages, AppleHealthIntegrator.integrate, core unified_records insertion and Store.acknowledge. The CLI creates a separate Runtime, so inject at the class or shared temporary database level. ChannelSyncService.lease and guard provide contention and active-check boundaries.

## Implementation checks

From the assigned development root, Python 3.15.2 on macOS with temporary synthetic runtimes and loopback only. I checked local core import resolution, the frozen manifest including the unified model reference and all three evaluator files, and JSON examples and changed Apple Health links.

```sh
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
T=tests/evaluation/apple_health_service
"$P" -m unittest discover -s "$T" -p test_preflight.py -v
"$P" -m unittest discover -s "$T" -v
"$P" -m unittest discover -s tests
"$P" -m unittest discover -s tests/evaluation/apple_health_model
"$P" -m pip check
"$P" tests/apple_health_client.py
```

- Preflight 1/1 and frozen suite 15/15 including C01–C14. Earlier development runs exposed a reset on oversize writes and a simultaneous-session scope issue. Both were corrected and rerun. Concurrent same-process listeners sharing the same runtime, host, namespace and caller resolve each live token to its own issuing session.
- Repository 302/302 including four added development tests. Model 7/7. No broken dependencies. The client verified private file permissions, discovery, binding, upload, replay, terminal receipt, profile and token expiry across restart. A separate 32-part loopback probe split a UTF-8 character, accepted a 67,108,864-byte record with 200 and rejected 67,108,865 bytes with 422.
- Ran the contract demo in TemporaryDirectory with the same interpreter and `-m core --runtime-dir ROOT demo`. Sync succeeded. Verified observations 60, 70, 80 through public query, nonempty HTML (1184 bytes) and manifest (721 bytes) before cleanup.
- No live Apple, physical iOS, LAN or real keyring checks. The client simulates iOS in Python. HTTP is plaintext and pairing trusts the reported Apple identifier. Explicit sleep links expect an existing bed, with pending work recoverable offline. Full independent D-case evidence and the verdict remain with evaluation.
