"""Development regressions for the synthetic Apple Health client and receiver."""
from contextlib import ExitStack
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from apple_health_client import Keys, bind, page, request, serve
from core.adapters.link.apple_health.store import Store
from core.bootstrap import bootstrap

Q = 'HKQuantityTypeIdentifier'
START = '2026-01-01T00:00:00Z'
END = '2026-01-01T00:10:00Z'


def quantity(value, unit):
    return dict(value=value, unit=unit)


class AppleHealth(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.runtime = bootstrap(stack.enter_context(TemporaryDirectory()), key_store=Keys())
        self.owner = self.runtime.operations().accounts.create('Test').account_id
        self.ops = self.runtime.operations(self.owner)
        self.session = stack.enter_context(serve(self.runtime, self.owner))
        bind(self.session, self.owner)

    def put(self, payload, status=200, stream=None, ordinal=0):
        path = f'accounts/{self.owner}/streams/{stream or uuid4()}/pages/{ordinal}'
        return request(self.session, 'PUT', path, payload, status)

    def rows(self, entity):
        return self.ops.health.query(entity=entity).records

    def test_uuid_tombstone_survives_new_streams_and_offline_replay(self):
        conn, = self.ops.connections.list()
        store = self.runtime.engine.links['apple_health'].channel_store()
        payload = page('quantity', Q+'StepCount', dict(quantity=quantity(37, 'count')), end_date=END)
        sample = payload['records'][0]
        original, stale, orphan = uuid4(), uuid4(), uuid4()
        self.put(payload, stream=original)
        recent = dict(payload, records=[dict(sample, data=dict(quantity=quantity(42, 'count')))])
        self.put(recent)
        self.assertEqual(self.rows('step_count')[0].payload.count, 42)
        self.put(dict(payload, records=[dict(operation='delete', uuid=sample['uuid'].upper())]))
        tombstone, = store.current(conn)
        self.assertEqual((tombstone.revision, tombstone.payload['operation']), (3, 'delete'))

        def withdrawn():
            self.assertEqual(store.current(conn), [tombstone])
            self.assertFalse(self.rows('step_count'))
            self.assertEqual(store.pending_count(conn), 0)

        withdrawn()
        self.assertTrue(self.put(payload, stream=original)['page']['duplicate'])
        receipt = self.put(payload, stream=stale)['page']
        self.assertFalse(receipt['duplicate'])
        self.assertEqual(receipt['collection']['new_revisions'], 0)
        self.assertEqual(receipt['integration']['confirmed_revisions'], 1)
        self.assertEqual(self.put(payload, stream=stale)['page'], dict(receipt, duplicate=True))
        self.assertEqual(self.put(recent)['page']['collection']['new_revisions'], 0)
        withdrawn()
        with patch.object(Store, 'ingest', side_effect=OSError):
            self.put(payload, 503, orphan)
        for _ in range(2):
            self.assertEqual(self.ops.sync.recover()['status'], 'succeeded')
            withdrawn()
        self.assertTrue(self.put(payload, stream=orphan)['page']['duplicate'])
        self.assertEqual(self.ops.integration.reintegrate(connection_id=conn.connection_id)['status'], 'succeeded')
        withdrawn()
        archive = self.runtime.archive
        batch, = [b for b in archive.batches(conn) if b.archive_id == receipt['page_id']]
        self.assertEqual(archive.read(batch, conn), json.dumps(payload, ensure_ascii=False).encode())

        other = self.ops.accounts.create('Other').account_id
        with serve(self.runtime, self.owner) as session:
            request(session, 'POST', 'account-bindings',
                    dict(account_id=other, apple_user_id='synthetic.other'), 201)
            request(session, 'PUT', f'accounts/{other}/streams/{stale}/pages/0', payload)
        row, = self.ops.health.query(account_id=other, entity='step_count').records
        self.assertEqual(row.payload.count, 37)
        withdrawn()
        distance = page('quantity', Q+'DistanceWalkingRunning', dict(quantity=quantity(10, 'm')),
                        uuid=sample['uuid'], end_date=END)
        self.put(distance)
        self.assertEqual(self.rows('activity_distance')[0].payload.meters, 10)
        self.assertFalse(self.rows('step_count'))

    def test_orphan_evidence_and_ack(self):
        payload = page('quantity', Q+'StepCount', dict(quantity=quantity(7, 'count')), end_date=END)
        stream = uuid4()
        self.put(payload, 409, stream, 1)
        with patch.object(Store, 'ingest', side_effect=OSError):
            self.put(dict(payload, terminal=False), 503, stream)
        self.assertFalse(self.rows('step_count'))
        for _ in range(2):
            self.assertEqual(self.ops.sync.recover()['status'], 'succeeded')
        self.assertEqual(len(self.rows('step_count')), 1)
        self.assertFalse(self.ops.health.query(entity='step_count').coverage['channels'])
        payload['records'][0]['data']['quantity']['value'] = 9
        with patch.object(Store, 'acknowledge', side_effect=OSError):
            response = self.put(payload, 202, stream, 1)
            self.assertEqual(response['page']['integration']['pending_revisions'], 1)
        row, = self.rows('step_count')
        self.assertEqual(row.payload.count, 9)
        self.ops.sync.recover()
        self.assertEqual(self.rows('step_count'), (row,))
        self.assertEqual(self.put(payload, stream=stream, ordinal=1)['stream']['integration_state'], 'complete')

    def test_series_workout_pressure_and_mixed_sync(self):
        series = [dict(start_date=t, quantity=quantity(n, 'count/min')) for t, n in [(START, 60), (END, 80)]]
        self.put(page('quantity', Q+'HeartRate', dict(quantity=quantity(70, 'count/min'), series=series),
                      end_date=END))
        self.assertEqual(sorted(r.payload.bpm for r in self.rows('heart_rate')), [60, 80])
        self.put(page('workout', 'HKWorkoutTypeIdentifier', dict(activity_type=37,
                      active_duration=quantity(480, 's'), energy=quantity(10, 'kcal')), end_date=END))
        workout, = self.rows('workout_session')
        self.assertEqual((workout.payload.active_duration_seconds, workout.payload.energy_kcal), (480, 10))
        members = [dict(type_identifier=Q+'BloodPressure'+role, uuid=str(uuid4()), quantity=quantity(v, 'mmHg'))
                   for role, v in [('Systolic', 120), ('Diastolic', 80)]]
        self.put(page('correlation', 'HKCorrelationTypeIdentifierBloodPressure', dict(members=members)))
        for m in members:
            self.put(page('quantity', m['type_identifier'], dict(quantity=m['quantity']), uuid=m['uuid']))
        bp, = self.rows('blood_pressure')
        self.assertEqual(bp.payload.diastolic_mmhg, 80)
        links = self.ops.integration.related(entity_id=bp.entity_id)
        for link in links['pressure_members']:
            reverse = self.ops.integration.related(channel_record_id=link['member_record_id'])
            self.assertIn(link, reverse['pressure_members'])
        self.ops.connections.connect('demo')
        result = self.ops.sync.run(source='all', start=START, end='2026-01-04T00:00:00Z')
        self.assertEqual(result['push'][0]['status'], 'push_only')
        self.assertEqual(sorted(r.payload.value for r in self.rows('legacy_observation')), [60, 70, 80])

    def test_traits_and_rings(self):
        for name, value in [('BloodType', 1), ('BiologicalSex', 2),
                            ('DateOfBirth', dict(year=1990, month=2, day=1))]:
            p = page('characteristic', 'HKCharacteristicTypeIdentifier'+name, dict(value=value), observed_at=START)
            self.put(dict(p, selection=dict(kind='snapshot')))
        profile = self.ops.health.profile()['profile']
        self.assertEqual([profile[k] for k in ('blood_type', 'biological_sex', 'birth_date')],
                         ['A+', 'male', '1990-02-01'])
        data = dict(move_mode='duration', move_duration=quantity(3, 'min'), exercise_duration=quantity(5, 'min'),
                    stand=quantity(2, 'count'), stand_goal=quantity(12, 'count'))
        p = page('activity_summary', 'HKActivitySummary', data, timezone='UTC', report_day='2026-01-01',
                 end_date='2026-01-02T00:00:00Z')
        self.put(dict(p, selection=dict(kind='report_day', timezone='UTC', start='2026-01-01', end='2026-01-02')))
        ring, = self.rows('activity_ring_summary')
        self.assertEqual((ring.payload.exercise_duration_seconds, ring.payload.stand_hours), (300, 2))

    def test_sleep_explicit_and_foreign_device(self):
        src = dict(source=dict(bundle_identifier='local.synthetic'))
        bed = page('category', 'HKCategoryTypeIdentifierSleepAnalysis', dict(value=0), end_date=END,
                   source_revision=src, device=dict(name='one'))
        self.put(bed)
        stage = page('category', 'HKCategoryTypeIdentifierSleepAnalysis', dict(value=4), end_date=END,
                     source_revision=src, device=dict(name='two'))
        self.put(stage)
        self.assertFalse(self.rows('sleep')[0].payload.stage_ids)
        stage['records'][0]['data']['in_bed_uuid'] = bed['records'][0]['uuid']
        self.put(stage)
        self.assertEqual(self.rows('sleep')[0].payload.total_sleep_seconds, 600)
