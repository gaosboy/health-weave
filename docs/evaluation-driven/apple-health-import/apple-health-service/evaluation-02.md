# Apple Health service evaluation 02

**FAIL** for candidate `00a21f98eed1a64718fdd0119eb2285e1930156a`, tree `d2938516b99473a83f4559571c0ea4f36f648a8a`, submission 01. The mandatory D05 withdrawal invariant failed. A new stream restored pre-deletion bytes under the same HealthKit identity. Return for repair. Per round 02 dispatch, testing stopped after confirmation. No other acceptance results are inferred.

## Independent evidence

[Service SPEC v3.1](unit-spec.md) requires that pre-deletion data cannot overwrite a newer tombstone. See [contract v1](evaluation-contract-v1.md) gate 2 and [cases v1](evaluation-cases-v1.md) D05. All three frozen Python file hashes matched the manifest. Tracked checkout clean. The standalone IPv4 bind, connect, accept and byte exchange on 127.0.0.1 port 53527 succeeded before testing. The actual CLI receiver listened on 127.0.0.1 port 53534. No socket substitution. Temporary synthetic keys and data only.

The actor uploaded for Alpha over one bound connection. All four PUTs used ordinal zero, a terminal page, the same step type and UUID, and returned HTTP 200 with complete integration. Pending count was zero at every observation. The first and last request bodies were the same bytes.

| Action | Channel head | ToolChain step_count |
| --- | --- | --- |
| Stream A upsert | 1 upsert | One row, 37 |
| Stream B explicit UUID deletion | 2 delete | Empty |
| Retry A, duplicate true | 2 delete | Empty |
| Stream C replay of A, duplicate false, new_revisions 1 | 3 upsert | One row, 37, same entity ID |
| sync.recover then integration.reintegrate, inspected after each | 3 upsert both times | One row, 37 both times |

Expected the deleted identity to remain withdrawn through C and both offline operations. The live upload caused the resurrection. Offline operations preserved it. The duplicate control distinguishes page idempotence from sample identity. In core/adapters/link/apple_health/store.py around lines 207–220, ingest compares the current payload hash and advances the head on changed content. The old upsert differs from the tombstone. Verify the repair at the channel head and public query boundaries, including fresh streams and offline replay.

## Reproduction

From the assigned evaluation checkout with the unchanged suite, run the following. The last assertion fails on this candidate.

```sh
PYTHONPATH="$PWD" /Users/gaosboy/Projects/health-weave/.venv/bin/python -B - <<'PY'
import runpy
m = runpy.run_path('tests/evaluation/apple_health_service/test_service.py')
c = m['Service']('test_C06')
try:
    c.setUp()
    conn = c.bind()
    store = c.rt.engine.links['apple_health'].channel_store()
    r = m['sample'](37)
    body = m['encode'](m['page'](r))
    a, b, d = [m['uid']() for _ in range(3)]
    def inspect():
        head, = store.current(conn)
        rows = c.rows()
        print(head.revision, head.payload['operation'], len(rows), store.pending_count(conn))
        return rows
    c.put(body, a)
    original, = inspect()
    c.put(m['page'](dict(operation='delete', uuid=r['uuid'])), b)
    assert inspect() == ()
    assert c.put(body, a)['page']['duplicate']
    assert inspect() == ()
    receipt = c.put(body, d)['page']
    print(receipt['duplicate'], receipt['collection']['new_revisions'])
    live = inspect()
    c.ops.sync.recover(account_id=c.a)
    recovered = inspect()
    c.ops.integration.reintegrate(account_id=c.a, connection_id=conn.connection_id)
    rebuilt = inspect()
    assert live == recovered == rebuilt == ()
finally:
    c.doCleanups()
PY
```

[Round 01](evaluation-01.md) remains unchanged. No application or suite edits.
