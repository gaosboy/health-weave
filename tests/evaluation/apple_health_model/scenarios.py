"""v1 scenario oracles. Bind only input construction to the submitted projection API."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass
from threading import Barrier
from unittest import TestCase

check = TestCase()


def mapping(x):
    return asdict(x) if is_dataclass(x) else x


def profile(h, owner):
    data = mapping(h.ops.health.profile(account_id=owner))
    check.assertEqual(data['account_id'], owner)
    check.assertEqual(data['data_revision'], h.ops.health.query(account_id=owner).data_revision)
    return mapping(data['profile']), mapping(data['fields'])


def rows(h, owner, entity):
    result = h.ops.health.query(account_id=owner, entity=entity)
    for r in result.records:
        check.assertEqual(r.account_id, owner)
        check.assertEqual(r.entity_type, entity)
    return result.records


def profile_sequence(h):
    a, b = h.owners
    late = '2026-03-02T01:00:00+08:00'
    latest = '2026-03-01T18:00:00Z'
    for owner in (a, b):
        h.measure(owner, 'w', 'weight_kg', 70, latest)
    control = profile(h, a)
    h.measure(b, 'old', 'weight_kg', 65, late)
    check.assertEqual(len(rows(h, b, 'body_weight')), 2)
    check.assertEqual(profile(h, b)[0]['weight_kg'], 70)
    h.measure(b, 'same', 'weight_kg', 70, latest)
    check.assertEqual(profile(h, b)[0]['weight_kg'], 70)
    h.measure(b, 'other', 'weight_kg', 71, '2026-03-02T02:00:00+08:00')
    check.assertEqual(mapping(profile(h, b)[1]['weight_kg'])['state'], 'conflict')
    h.remove(b, 'other')
    check.assertEqual(profile(h, b)[0]['weight_kg'], 70)
    h.remove(b, 'same')
    h.remove(b, 'w')
    check.assertEqual(profile(h, b)[0]['weight_kg'], 65)
    check.assertEqual(len(rows(h, b, 'body_weight')), 1)
    gate = Barrier(2, timeout=10)

    def submit(field, value):
        gate.wait()
        h.measure(b, field, field, value, latest)

    with ThreadPoolExecutor(2) as executor:
        futures = [executor.submit(submit, k, v) for k, v in
                   [('height_m', 1.75), ('body_mass_index', 21)]]
        for future in futures:
            future.result()
    h.restart()
    values, evidence = profile(h, b)
    for k, v in [('height_m', 1.75), ('body_mass_index', 21), ('weight_kg', 65)]:
        check.assertEqual(values[k], v)
        check.assertTrue(mapping(evidence[k])['observed_at'])
    check.assertEqual(len(rows(h, b, 'body_height')), 1)
    check.assertEqual(profile(h, a), control)


def sleep_sequence(h):
    a, b = h.owners

    def event(owner=b):
        one, = rows(h, owner, 'sleep')
        return one

    for owner in (a, b):
        h.interval(owner, 'window', 'in_bed', 0, 480)
        h.interval(owner, 'first', 'core', 30, 270)
    control = event(a)
    identity = event().entity_id
    h.interval(b, 'last', 'asleep_unspecified', 285, 435)
    h.interval(b, 'wake', 'awake', 270, 285)

    def verify(asleep, total):
        record = event()
        check.assertEqual(record.entity_id, identity)
        data = mapping(record.payload)
        check.assertEqual(data['kind'], 'unknown')
        check.assertEqual(data['in_bed_seconds'], 28800)
        check.assertEqual(data['observed_asleep_seconds'], asleep)
        check.assertEqual(data['observed_awake_seconds'], 900)
        check.assertEqual(data.get('total_sleep_seconds'), total)

    verify(23400, None)
    h.interval(b, 'duplicate', 'core', 100, 200)
    verify(23400, None)
    h.interval(b, 'first', 'core', 0, 270)
    h.interval(b, 'tail', 'rem', 435, 480)
    verify(27900, 27900)
    h.restart()
    h.replay(b)
    verify(27900, 27900)
    h.remove(b, 'tail')
    verify(25200, None)
    h.remove(b, 'window')
    check.assertFalse(rows(h, b, 'sleep'))
    check.assertTrue(rows(h, b, 'sleep_stage_interval'))
    for key in ('first', 'last', 'wake', 'duplicate'):
        h.remove(b, key)
    check.assertFalse(rows(h, b, 'sleep_stage_interval'))
    check.assertEqual(event(a), control)


def run(factory):
    for scenario in (profile_sequence, sleep_sequence):
        with factory() as harness:
            scenario(harness)
