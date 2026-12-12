# Verification

[中文](verification-zh.md) · [Entry](../../AGENTS.md)

Read when selecting checks or validating a change. Use the [test index](../../tests/README.md) to select focused suites. Verify actual output before claiming success.

Every feature or behavior change also requires a verdict from the active unit's independent evaluation Session. Use the [independent development and evaluation guide](independent-evaluation.md) to define acceptance cases before implementation. Before advancing to the next unit, verify a `PASS` for the exact candidate and obtain the user's confirmation of the report.

## Environment and baseline commands

Python 3.11+; file locking currently supports macOS/Linux. Run from the repository root, using the single project `.venv/`. Create/install it if absent or installation metadata changed:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

For implementation changes, run the relevant tests and the full suite before delivery:

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m pip check
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

The synthetic demo reuses its accounts/connection and reports three resting-heart-rate values (60, 70, 80 bpm) with a mean of 70 bpm. Check that the returned HTML report and manifest exist and are usable; generated products remain ignored. Never use real authorization or a default-runtime reset as a smoke check.

For platform snapshot changes, check the modified specification for valid JSON, local references, and available OpenAPI semantics. Record known specification gaps with the channel references.

## Choose checks by impact

- Models, Engine, sync, and storage: account scope, encryption/missing keys, mapping failure, rollback, recovery, idempotency, source revisions and deletion, bidirectional associations, overwrite, and integrator replacement.
- Applications: fixed analysis snapshots, cache/publication, CLI/API/Skill behavior, and shared assets.
- OAuth: platform doubles, temporary keys/stores, callback/error handling, endpoint/scope pairing, and migration/recovery behavior.
- Packaging/install changes: editable installation, dependency consistency, wheel execution outside source, packaged resources, and consumer Skill contents. Use disposable external directories; do not leave extra environments or build residue in the project.
- Documentation-only changes: check local links (including anchors where changed), directory indexes, bilingual parity, README language rules, and accuracy against current code/runtime documentation. Do not run unrelated real-platform operations.

Framework tests do not validate real OAuth, platform pagination, token rotation, complete deletion, or all keyring/platform combinations. Report these limits when relevant. New capability claims require matching implementation evidence, not just target design text.

Before committing, inspect the final diff and staged content, run `git diff --check`, and check final Git status. Record the commands/results and any checks not run. Delivery conventions are in [delivery](delivery.md).
