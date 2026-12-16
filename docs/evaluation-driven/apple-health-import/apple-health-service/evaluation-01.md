# Apple Health service evaluation 01

**BLOCKED** on 2026-12-16. The assigned sandbox denied IPv4 loopback bind. No confirmed mandatory implementation failure. This round cannot establish acceptance. Resume in this evaluator session with synthetic 127.0.0.1 TCP enabled and repeat all gates on the same tree.

## Identity and procedure

HEAD 00a21f98eed1a64718fdd0119eb2285e1930156a, tree d2938516b99473a83f4559571c0ea4f36f648a8a, base 47ee3043bed0a1a40df9ea87c9274a40660b4aaf. Tracked index and checkout clean. git diff --check passed. The 24-file full-index binary diff SHA-256 was 3c353ef60c959cba077b1c526e8c2225f14b8f39ffecddac8577c3e2dccb3d9e. Scope includes CLI, Link, integration, registration, Engine, ToolChain, contracts, docs, Skill template and tests. No Oura projection change.

Verified [submission 01](submission-01.md) SHA-256 11c6436440af4c2069d17dab7b2891eeeb09cedc6190fc7987ad745b9e947685 and [contract v1](evaluation-contract-v1.md) 8eb5d2c99df3f635e50581e3905cfa203a43ae8331a787037a2a456b2d29dba0. All seven manifest checks passed including [cases v1](evaluation-cases-v1.md) a312b666edfc3afb098ba60dd68912cda8b0c4996c644d7ef7240cd68266bc94 and unchanged executable suite v1. Python 3.15.2 imported core from the assigned evaluation checkout. Temporary directories, synthetic identities and keys only.

Run from docs/evaluation-driven/apple-health-import/.local/worktrees/apple-health-service/evaluation under the shared project. Commands run independently so later checks continue after errors.

```sh
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
T=tests/evaluation/apple_health_service
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
"$P" -c 'import socket; socket.socket().bind(("127.0.0.1",0))'
"$P" -m unittest discover -s "$T" -v
"$P" tests/apple_health_client.py
"$P" -m unittest discover -s tests
"$P" -m unittest discover -s tests/evaluation/apple_health_model
"$P" -m pip check
"$P" "$T/local01.py"
"$P" "$T/probes01.py" -k test_D -v
```

The standalone bind raised PermissionError errno 1, Operation not permitted. Frozen discovery ran 15 in 0.382 s. C01 passed. Preflight and C02–C14 errored during setup. The CLI client timed out at ready.get after 10 s. This environment prohibits escalation.

## Supplemental observations

Two evaluator-only files under T preserve the additional commands. local01.py SHA-256 2edc65cedf1906e20e808fbec8786c8fc189f2c53d3514c9e2dbb378426e85a8 substitutes in-process socket pairs for TCP bind, accept and connect. It passes HTTP bytes through the candidate handler and uses real CLI, persistence and ToolChain reads. Port numbers printed by this harness are synthetic. It cannot validate TCP listening, connection shutdown or address policy. probes01.py SHA-256 956282db1c3e7364f35f29ab0d43c40677ca1fcf0be1e43c23119fc495038bbc adds independent fault and mapping probes. No frozen file was modified. The client and 18 tests (14 frozen and four candidate tests) succeeded in the supplemental environment, followed by 10/10 independent D probes. All rows below except C01 remain **BLOCKED** for required transport or regression evidence. These observations do not waive any remaining v1 assertions.

| Case | Observed evidence |
| --- | --- |
| C01 PASS | CLI serve help returned zero. |
| C02 | Active list, 401, 201/200 same connection, 409 binding conflicts and capability limits passed. |
| C03 | Three distinct digest errors and scope failures left evidence unchanged. Four signed invalid bodies archived. Corrected bytes and reverse association matched. |
| C04 | Open ordinal 0, closed at 2, stable duplicate, one retained result after empty rescan. |
| C05 | Atomic malformed rejection, 501 rejected, 500 accepted at 8 MiB, extra byte rejected. |
| C06 | Same UUID yielded separate 0 and 9 records. Alpha deletion, replay and purge preserved Beta evidence and receipt. |
| C07 | Both weight measurements retained, 72 fell back to 69, independent height and other fields preserved. |
| C08 | Core offset 600, observed 1800, complete 3600, orphan survived bed removal. |
| C09 | Typed vital checks including SDNN, ratio .98, active and basal 10 each, distance 120 and future confirmation passed. |
| C10 | Partial 202, duplicate, invalid digest, corrected final and idempotent abandonment passed. |
| C11 | Core trigger gave 202 with one pending and zero visible. Recovery confirmed same page and stable entity. |
| C12 | Missing key gave 503 without evidence change. |
| C13 | Absent and repeated lengths returned 400 without records. |
| C14 | Concurrent identical requests produced one first acceptance, stable page ID and one record. |
| D01 | Synthetic client discovery through restart passed over socket pairs. Inactive Beta excluded and disabled binding rejected before archive. Source inspection found private 0600 exclusive file, 32 random bytes, session cleanup and private IPv4 option. Actual listener, inactive actor/connection replay and full log review remain open. |
| D02 | Bad MD5 preserved counts in six channel tables. Nine native-only families round-tripped exact payloads with zero unified rows. Full pre-error inventory, encryption and specialized native fixtures still need verification. |
| D03 | Upper-bound start, reversed range and bad zone rejected. Crossing end retained. Disjoint day, second zone and anchor produced four entries and one row. Multi-owner coverage and visibility matrix outstanding. |
| D04 | Split UTF-8, 32 parts, 67108864 bytes accepted once, 67108865 rejected 422. Bad Base64 and foreign small continuation rejected. Earlier large foreign writes encountered BrokenPipe during early rejection on socket pairs. Recheck over TCP including restart, competing records and abandonment. |
| D05 | Abort before pages insert left one archive and zero heads. Two recoveries yielded one row. Candidate orphan test also exercised failed ingest after skipped ordinal. Remaining historical conflicts, abandoned orphan and archive failure need TCP run. |
| D06 | Second unified insert aborted. 202, one confirmed, one queued, one visible, no integrated end. Failed acknowledgment left two visible. Two further recoveries cleared work without duplicates. Recheck repeated touches, budget and foreign pending isolation. |
| D07 | Held lease gave retryable 409 before archive. Cleared key map gave 503. Mixed demo yielded push_only plus 60/70/80. Purge race, restart and other lease contenders remain open. |
| D08 | Two devices yielded 1 and 2. Two estimate behaviors distinct. Candidate tests verified series 60/80, active workout 480 and pressure links. Remaining mapping, unit and lineage checks require completion. |
| D09 | Equal-time mass conflict resolved to 70 after delete. Candidate tests verified three traits and duration ring with exercise 300 and stand 2. Other states, energy mode, zone and cleanup checks remain open. |
| D10 | Equivalent shifted eight-hour fixture gave 28800/23400/900, absent total and 3600 conflict. Foreign device stayed separate until explicit link. Offset change, ambiguous windows and full withdrawal evidence remain open. |
| D11 | Repository ran 302 in 50.857 s with 23 errors including Apple startup and Oura callback and transport socket failures. Rerun before attributing all errors. Model 7/7, pip check clean. In TemporaryDirectory used bootstrap(root,demo_keys=True), cli.main.demo(runtime) and operations(actor).health.query(account_id=owner). Observed succeeded, 60/70/80, HTML 1184 bytes and manifest 721 bytes. The exact contract CLI demo also passed both artifact checks. Repeat full regression with loopback. Git staging of supplemental scripts failed on worktree index.lock permission. |

Preserve this report and supplemental scripts for the next run. No application edits or shared-document commit.
