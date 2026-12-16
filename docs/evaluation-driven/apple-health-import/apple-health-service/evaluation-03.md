# Apple Health service evaluation 03

**PASS** on 2026-12-16 for `1fb78c5e5aba7dbd7f3e2672bf24264bf2973e0b`, tree `6b5338b1ca69f63c95d00515c4d4e13c72265e52`. Parent 00a21f98eed1a64718fdd0119eb2285e1930156a. The [round 01](evaluation-01.md) TCP blocker is resolved. The [round 02](evaluation-02.md) D05 failure no longer reproduces. This verdict covers the candidate's prospective behavior. It does not establish migration of histories overwritten by the earlier candidate.

Verified [submission 02](submission-02.md) SHA-256 f6b56be7d83ec7edc877d95d770b032305fd1617ee2a4bce7740f05311fb5106, [contract v1](evaluation-contract-v1.md) 8eb5d2c99df3f635e50581e3905cfa203a43ae8331a787037a2a456b2d29dba0 and all seven manifest entries including [cases v1](evaluation-cases-v1.md) a312b666edfc3afb098ba60dd68912cda8b0c4996c644d7ef7240cd68266bc94, approved SPEC v3.1, HTTP v2, model v3.1 and three unchanged suite files. Tracked tree and index clean. The repair diff contains Store, its API documentation and regression test only.

## Execution

macOS Python 3.15.2, core imported from the assigned evaluation worktree. Before testing, bound 127.0.0.1 port 54387, connected, accepted and verified a two-byte exchange. Real TCP throughout, temporary synthetic runtimes and key doubles. No socket substitution, external providers or real credentials. No AH overrides. From the evaluation checkout use these commands and the contract manifest checks.

```sh
R=/Users/gaosboy/Projects/health-weave
D=$R/docs/evaluation-driven/apple-health-import/apple-health-service
P=$R/.venv/bin/python
T=tests/evaluation/apple_health_service
export PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1 P T
git rev-parse HEAD HEAD^{tree}
git diff --check 47ee3043 HEAD
sed -n '/^PYTHONPATH=/,/^PY$/p' "$D/evaluation-02.md" | bash
"$P" -m unittest discover -s "$T" -v
"$P" tests/apple_health_client.py
"$P" -m unittest discover -s tests
"$P" -m unittest discover -s tests/evaluation/apple_health_model
"$P" -m pip check
sed -n '/^"\$P" -c .*subprocess,sys,tempfile/,/^    assert any("manifest"/p' "$D/evaluation-contract-v1.md" | bash
"$P" "$T/tcp03.py" -k test_D -v
"$P" "$T/more03.py" -k more -v
"$P" "$T/end03.py" -k end0 -v
"$P" "$T/last03.py" -k last -v
```

Additional evaluator probes under T passed 10, 8, 4 and 2 tests respectively. tcp03.py uses the prior probes with the local01 import removed. SHA-256 values follow in execution order. Git denied worktree index.lock creation, so evaluator files remain untracked in the assigned checkout.

```text
bcc989c19cc0b7181d4fd536c84528ed5eee121c9328621b0e6927ffa1d0a3cb  tcp03.py
f79d695ce0bd4a52df80c7460dad7ee739206d0e8a800670ab6d71a407b6409a  more03.py
d2b0d7f79677b98fa8844936c851f8d0915f113d8e8068d4a406bef34d9cb7e2  end03.py
50476a6fada0f2cb529fe9b46c594381d8ff802ed001973c7f3fe2887342fad5  last03.py
```

## Frozen results

Preflight and C01–C14 passed 15/15 in 11.782 seconds.

| Case | Result and evidence |
| --- | --- |
| C01 | PASS. CLI help exited zero and advertised serve. |
| C02 | PASS. Three minimal active entries, missing/bad credentials 401, creation 201, restoration 200, conflicts 409 and advertised limits matched. |
| C03 | PASS. Missing, invalid and mismatched MD5 and unauthorized writes left no archive. Four signed malformed bodies archived exactly. Corrected page resolved through explain and both association directions. |
| C04 | PASS. Open 0, rejected conflicts and gaps, terminal 1 closed at 2. Duplicate retained ID and counts. Empty rescan and recovery retained one row. |
| C05 | PASS. Invalid mixed pages produced no rows. Rejected 501 and 8 MiB plus one. Accepted 500 at exactly 8 MiB. |
| C06 | PASS. Same UUID produced distinct entities 0 and 9. Alpha deletion, replay, recovery and purge preserved Beta archive, receipt and result. |
| C07 | PASS. History 69 and 72 kg. Latest deletion restored 69 without changing independent fields, including 1.75 m and 0.8 m. |
| C08 | PASS. Offset 600, observed 1800, missing total then 3600 on same event. Orphan stage retained without offset. |
| C09 | PASS. 70 bpm, SDNN 45 ms, ratio .98, 15/min, 37 C, two distinct 10 kcal records, 120 m and one processed future revision. |
| C10 | PASS. 33 rejected. Partial and replay 202 with zero records. Invalid completion rejected, valid completion yielded one. Abandon idempotent. |
| C11 | PASS. Core abort produced 202 with one pending, zero visible. Recovery confirmed same receipt, reintegration retained entity ID. |
| C12 | PASS. Missing keys gave 503 and unchanged evidence, keys and single result. |
| C13 | PASS. Absent and duplicate lengths gave 400 without evidence or rows. |
| C14 | PASS. Two concurrent PUTs produced one initial acceptance and one durable page ID with one row. |

## Supplementary gates

Evidence combines independent TCP probes, frozen tests, direct execution of candidate regressions and source inspection.

| Gate | Result and evidence |
| --- | --- |
| D01 | PASS. CLI client completed discovery, binding, replay, profile and restart checks. Private token file, inactive account exclusion, disabled actor, binding and connection rejection verified. No secret markers in observed responses or listener output. Inspected private host selection, token generation, opaque reference, logging suppression, API v1, apple-health-1 schema, apple-health-1.0 integrator and documentation. |
| D02 | PASS. Before/after channel dump, archive and selected core tables unchanged on rejected writes. Provider files lacked plaintext markers. Authenticated revisions preserved nine documented native specimen trees exactly, zero unified rows. Store inspection verified encrypted scope, payload and parent keys. |
| D03 | PASS. Upper-bound start, reversed and invalid zone rejected. Crossing end retained. Four distinct entries for disjoint days, changed zone and anchor. No open coverage. Decrypted visibility matched input. Alpha and Beta coverage independent. Snapshot and day selections exercised in D09. |
| D04 | PASS. Split UTF-8 over 32 parts, 67108864 bytes accepted, next byte rejected. Bad Base64, skipped, competing, corrupted, malformed and foreign continuation rejected. Restart resumed. Foreign abandon rejected. Local abandon left zero parts and preserved prior complete row. |
| D05 | PASS. Verbatim reproduction on port 54391 yielded revision 1 upsert then revision 2 delete. Original duplicate stayed withdrawn. Fresh stream returned duplicate false and zero new revisions. Head remained 2 delete, zero rows and zero pending through recovery and reintegration. Archive failure gave 503 and retry succeeded. Trigger abort before pages insert left one archive and no head, two recoveries yielded one row. Abandoned orphan stayed excluded. Candidate tests also exercised skipped ordinal, changed content and archived stale replay across owners and resources. |
| D06 | PASS. Second insert abort yielded 202, one confirmed, one pending, one visible and no integrated end. Failed acknowledgment left two visible. Two recoveries cleared work without duplicates. Oversized device evidence twice produced one pending revision with prior result retained. Foreign association and purge failed. Beta pending, heads, windows, receipt and rows matched before and after Alpha purge. Beta recovery cleared its queue. |
| D07 | PASS. Held lease gave retryable 409 and SYNC_RUNNING for recovery and reintegration. Purge injected immediately before guard yielded 403 with no archive or rows. Lost keys after reopen gave KEY_UNAVAILABLE and no replacement. Apple-only run succeeded. Mixed push_only and demo 60/70/80 passed. |
| D08 | PASS. Two device values 1 and 2, series 60/80 excluding 70, distinct resting/walking estimates, mean 70 with data.quantity conversion and UTC 16:00 prior day. Deviation omitted. Pressure member links reversed, incomplete pair omitted. Mindfulness, 480 active seconds and absent workout energy verified. Reviewed field paths, child keys and rule versions. |
| D09 | PASS. Three characteristics mapped. Blood type survived empty, unknown, unreadable and reintegration, explicit null cleared it. Weight conflict resolved by deletion. Duration ring gave 300 exercise seconds and 2 stand hours. Same-day revision and zone separation yielded 90 and 120 kcal with goals 300 and 12. |
| D10 | PASS. Shifted eight-hour fixture gave 28800 in bed, 23400 asleep, 900 awake and absent total. Overlap counted once, conflict 3600. Offset transition yielded 7200 seconds. Ambiguous windows detached stage, withdrawal restored unique link. Foreign device and explicit link tested separately. |
| D11 | PASS. Repository 303/303 in 15.987 s, model 7/7, pip check clean. Temporary CLI demo exited successfully with nonempty HTML and manifest. Mixed sync verified observations 60,70,80. Diff whitespace clean. No Oura projection changes. |

No changes to implementation, frozen files or earlier reports. This evaluation covers synthetic local operation only.
