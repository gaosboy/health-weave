# Apple Health service evaluation contract v1

Frozen before development for apple-health-service at clean baseline 47ee3043bed0a1a40df9ea87c9274a40660b4aaf. The approved specifications and accepted baseline interfaces determine behavior. This is a design handoff. No candidate verdict has been issued.

## Immutable inputs and suite

SHA-256 over exact file bytes. Document paths resolve from UNIT_DIR, test paths from the evaluation checkout. Keep this manifest and [case definitions](evaluation-cases-v1.md) fixed across submissions.

```text
512bbbe8fc803b48598289d9147602c23460824d9ed964e904e483f3dce9f637  unit-spec.md
ddca3d630b3883180c4a2194b31a5d8bd05ce8aae2be2f7a86484829f3cd26dd  api-contract.md
e5fbd8b0bf243d6305c7f2d2c28cce60a2cc4f40c3063d61fbaba83afd003acb  ../unified-health-model/unit-spec.md
a312b666edfc3afb098ba60dd68912cda8b0c4996c644d7ef7240cd68266bc94  evaluation-cases-v1.md
95712bd6e30f7bcb2ebd934482ac8e3fab8e508b5e62a0457a3a55d0c4724e5f  tests/evaluation/apple_health_service/launcher.py
5bcde126b2b0a53646d6e2e4b3b095bf21f03fd09535b18a6ae41e20ef954583  tests/evaluation/apple_health_service/test_preflight.py
1b4511b2b1789f54bf0bf0107fe349103f37f8733bd7c109c1fd878816da33a7  tests/evaluation/apple_health_service/test_service.py
```

The first three files are service SPEC v3.1, HTTP v2 and unified model SPEC v3.1 including its mapping, sleep and profile rules. The remaining files form cases and executable suite v1. Check candidate commit and full diff against baseline independently. Run in a clean isolated candidate checkout with the unchanged suite overlaid at the listed paths. Keep evaluator artifacts outside the development submission.

## Acceptance gates

1. C01–C03, C13, D01–D02 require all six real HTTP routes, active scoped pairing and credential lifecycle, unambiguous framing, exact MD5 ordering, encrypted byte fidelity and zero unauthorized state changes. Check HTTP v2 envelopes and codes including retryability. Require bounded safe responses and logs.
2. C04–C06, C10, C14, D03–D05 require serial durable collection, atomicity, identity and SHA-256 replay, strict validation, stated inclusive budgets, complete fragment reconstruction and independent completion windows. Compare authenticated archives and channel state to public records for two Owners and a separate actor.
3. C11–C12, D05–D07 require evidence across each failure boundary, leased active writes, recovery based on historical eligibility, separate collection and integration progress, idempotent offline repair and isolated cleanup.
4. C06–C09, D08–D10 require all mapped families, native-only retention, independent field history and retraction, sleep relations, time, units, stable identities and field lineage. Use runtime.operations(actor) with explicit account_id for health.query, health.profile, health.explain and integration.related. Use ArchiveStore and private storage inspection solely for evidence. Never derive expectations from candidate mapping output.
5. D01 and D11 require delivery documentation, usable synthetic client, independent versioning and regression evidence.

Every C and D case is mandatory. PASS needs observed evidence for each, including manual checks. Confirmed violation means FAIL. Missing prerequisites or evidence without confirmed failure mean BLOCKED. Record exact submission, environment, commands, per-case counts, sanitized observations and reproductions in the numbered report. Recheck all gates on every new candidate. Preserve earlier reports. Changes to scope or oracles require main-agent clarification and newly versioned affected artifacts.

## Reproduction

Start at the candidate checkout root. Set PROJECT_ROOT to the shared project root containing .venv and UNIT_DIR to the approved document directory. EVAL_ROOT points to the assigned evaluation checkout. The default layout below also works from the assigned checkout. Use only synthetic local data and loopback. Inspect candidate startup before running. Exclude platform access, LAN traffic, actual keyring, real credentials and real health data. Downstream platform timeouts are outside this push unit. Use bounded HTTP waits, injected local dependency failures and lease contention.

```sh
set -eu
PROJECT_ROOT="${PROJECT_ROOT:-$(cd "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")" && pwd)}"
UNIT_DIR="${UNIT_DIR:-$PROJECT_ROOT/docs/evaluation-driven/apple-health-import/apple-health-service}"
EVAL_ROOT="${EVAL_ROOT:-$UNIT_DIR/../.local/worktrees/apple-health-service/evaluation}"
P="$PROJECT_ROOT/.venv/bin/python"
T=tests/evaluation/apple_health_service
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD
git status --short
git diff --check 47ee3043bed0a1a40df9ea87c9274a40660b4aaf HEAD
"$P" -c 'import core, pathlib, sys; print(sys.version); assert pathlib.Path(core.__file__).resolve().parent == pathlib.Path.cwd() / "core"'
manifest="$UNIT_DIR/evaluation-contract-v1.md"
grep -E '^[a-f0-9]{64}  ' "$manifest" | head -4 | (cd "$UNIT_DIR" && shasum -a 256 -c -)
grep -E '^[a-f0-9]{64}  tests/' "$manifest" | shasum -a 256 -c -
"$P" -m unittest discover -s "$T" -p test_preflight.py -v
"$P" -m unittest discover -s "$T" -v
```

The preflight uses a separate empty probe to verify local HTTP and ToolChain availability. It cannot satisfy a service case. C02–C14 send HTTPConnection requests to the actual receiver on 127.0.0.1. Keys lives in memory, the runtime in TemporaryDirectory. C01 checks CLI help. The baseline preflight passed and C01 exited 2 for missing apple-health. C02 could not start a receiver on baseline.

### Candidate wiring

The specifications leave CLI options, launch factory, fragment field names and some native JSON spellings unspecified. Defaults assume a stdlib server, port zero, --token-file with a private plain Bearer value and index,total,sha256,data fields. These are harness assumptions. Configure AH_ARGS as a JSON argument array with {file} for the temporary credential path and AH_PART_FIELDS as four comma-separated names in that semantic order. If necessary the evaluator supplies AH_FIXTURE pointing to a reviewed wiring file under the same suite directory, recording path, contents and digest. It exports serve(runtime, actor) as a context manager yielding (loopback_port, bearer) for an independent session on that same runtime, and part(zero_based_index, total, hex_sha256, base64_text) returning the documented record_part object. No simulated service, response rewriting or replacement of public reads is permitted.

Where HTTP v2 leaves a rejection status ambiguous (for example an absent Owner route, alias, disabled connection or premature fragment closure), distinguish a harness mismatch from a violation. Require rejection at the specified boundary, matching documented error class and unchanged state. Confirm any discrepancy against approved text and preserve the original run. Refer unresolved material ambiguity to the main agent before verdict. Do not silently edit frozen tests.

### D11 regression commands

Run separately even after a service failure when safe. Use synthetic platform doubles only. Verify the demo status, observations and reported file paths before cleanup.

```sh
"$P" -m unittest discover -s tests
"$P" -m unittest discover -s tests/evaluation/apple_health_model
"$P" -m pip check
"$P" -c 'import subprocess,sys,tempfile
with tempfile.TemporaryDirectory() as root:
    subprocess.run([sys.executable,"-m","core","--runtime-dir",root,"demo"],check=True)
    from pathlib import Path
    files=list(Path(root).rglob("*"))
    assert any(p.suffix==".html" and p.stat().st_size for p in files)
    assert any("manifest" in p.name and p.is_file() and p.stat().st_size for p in files)'
```
