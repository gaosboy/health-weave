"""Frozen v1. Synthetic revisions at the Engine boundary."""
from contextlib import nullcontext
from dataclasses import asdict, fields, replace
from datetime import datetime
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from core.bootstrap import bootstrap
from core.engine.channel_integration import integrate
from core.language.channel import ChannelRevision
from core.language.health import entities as e
from core.language.integration import IntegrationResult
from core.language.models import HealthError

START = '2026-02-01T00:00:00+08:00'
END = '2026-02-01T01:00:00+08:00'
TYPES = {
    'body_height': 'BodyHeight', 'body_weight': 'BodyWeight',
    'heart_rate_variability': 'HeartRateVariability',
    'oxygen_saturation': 'OxygenSaturation', 'respiratory_rate': 'RespiratoryRate',
    'body_temperature': 'BodyTemperature', 'blood_pressure': 'BloodPressure',
    'step_count': 'StepCount', 'energy_expenditure': 'EnergyExpenditure',
    'activity_distance': 'ActivityDistance', 'activity_ring_summary': 'ActivityRingSummary',
    'sleep': 'Sleep',
}


class Model(unittest.TestCase):
    def test_M1(self):
        for key, name in TYPES.items():
            with self.subTest(key=key):
                self.assertIn(key, e.ENTITY_TYPES)
                self.assertEqual(e.ENTITY_TYPES[key].__name__, name)
        for key, names in {
            'activity_ring_summary': 'move_mode move_energy_kcal move_energy_goal_kcal '
            'move_duration_seconds move_duration_goal_seconds exercise_duration_seconds '
            'exercise_duration_goal_seconds stand_hours stand_goal_hours',
            'blood_pressure': 'systolic_mmhg diastolic_mmhg',
            'respiratory_rate': 'breaths_per_minute', 'body_temperature': 'celsius',
            'sleep': 'kind window_basis in_bed_seconds observed_asleep_seconds '
            'observed_awake_seconds total_sleep_seconds stage_durations',
        }.items():
            with self.subTest(key=key):
                self.assertIn(key, e.ENTITY_TYPES)
                self.assertFalse(set(names.split()) - {f.name for f in fields(e.ENTITY_TYPES[key])})

    def test_M2(self):
        for key, data, field, invalid in [
            ('step_count', {'count': 0.25}, 'count', [-1]),
            ('heart_rate_variability', {'value_ms': 42, 'method': 'sdnn'}, 'value_ms', [-1]),
            ('oxygen_saturation', {'ratio': 0.98}, 'ratio', [-0.01, 1.01, 98]),
        ]:
            with self.subTest(key=key):
                value = e.decode_payload(key, data)
                self.assertEqual(e.decode_payload(key, json.loads(json.dumps(asdict(value)))), value)
                for bad in invalid + [True, None, '1', float('nan'), float('inf'), -float('inf')]:
                    with self.subTest(bad=bad), self.assertRaises(ValueError):
                        e.decode_payload(key, dict(data, **{field: bad}))
                with self.assertRaises(ValueError):
                    e.decode_payload(key, dict(data, unit='kg'))
        for n in (0, 1):
            self.assertEqual(e.decode_payload('oxygen_saturation', {'ratio': n}).ratio, n)
        for method in ('', 'device-name'):
            with self.assertRaises(ValueError):
                e.decode_payload('heart_rate_variability', dict(value_ms=42, method=method))

    def test_M3(self):
        stage = e.SleepStageInterval('core', 'core', 'synthetic', None, 60)
        self.assertIsNone(e.decode_payload('sleep_stage_interval', asdict(stage)).offset_seconds)
        for n in (None, 0, 85):
            self.assertEqual(e.WorkoutSession('walk', active_duration_seconds=n).active_duration_seconds, n)
        with self.assertRaises(ValueError):
            e.WorkoutSession('walk', active_duration_seconds=-1)

    def test_P1(self):
        data = dict(height_m=1.72, weight_kg=72, body_mass_index=24, body_fat_ratio=0,
                    lean_body_mass_kg=60, waist_circumference_m=0.8, birth_date='2000-02-29',
                    biological_sex='female', blood_type='A+', reported_age=26)
        self.assertTrue(data.keys() <= {f.name for f in fields(e.HealthProfile)})
        for key in list(data)[:6]:
            with self.subTest(key=key):
                for bad in [-1, True, float('nan'), float('inf'), 1.1 if key == 'body_fat_ratio' else 0]:
                    with self.subTest(bad=bad), self.assertRaises(ValueError):
                        e.HealthProfile(**{key: bad})
        for n in (0, 1):
            self.assertEqual(e.HealthProfile(body_fat_ratio=n).body_fat_ratio, n)
        with self.assertRaises(ValueError):
            e.HealthProfile(birth_date='2001-02-29')


class Engine(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        self.runtime = bootstrap(self.root, demo_keys=True)
        self.actor = self.runtime.operations().accounts.create('A').account_id
        self.ops = self.runtime.operations(self.actor)
        self.owner = self.ops.accounts.create('B').account_id
        self.a, self.b = [self.ops.connections.connect('demo', account_id=x)
                          for x in (self.actor, self.owner)]
        self.runtime.engine.integrators['demo'] = SimpleNamespace(
            version='v1', integrate=lambda rev, ctx: self.output)

    def revision(self, conn, n=1):
        return ChannelRevision(conn.account_id, conn.connection_id, 'steps', 'same',
                               n, n, {}, 'archive-test', 'a' * 64, n)

    def apply(self, conn, rev):
        return integrate(self.runtime.engine, conn, rev, nullcontext)

    def test_A1(self):
        self.output = IntegrationResult('fixture', 'v1', (), 'channel_only')
        for owner in ('', None, self.actor):
            with self.subTest(owner=owner), self.assertRaises(HealthError):
                self.apply(self.b, replace(self.revision(self.b), account_id=owner))
        with self.runtime.repository.connect() as db:
            for table in ('channel_records', 'channel_integration_receipts', 'unified_records'):
                self.assertEqual(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0)

    def test_A2(self):
        ids = []
        for conn in (self.a, self.b):
            for n, count in enumerate((0, 2.5), 1):
                item = e.Projection('sample', 'step_count', e.decode_payload('step_count', {'count': count}),
                                    start=START, end=END)
                self.output = IntegrationResult('fixture', 'v1', (item,))
                rev = self.revision(conn, n)
                self.assertTrue(self.apply(conn, rev))
                scope = dict(entity='step_count', account_id=conn.account_id)
                page = self.ops.health.query(**scope)
                record, = page.records
                self.assertEqual(record.account_id, conn.account_id)
                self.assertEqual(record.payload.count, count)
                self.assertEqual(datetime.fromisoformat(record.start), datetime.fromisoformat(START))
                self.assertEqual(datetime.fromisoformat(record.end), datetime.fromisoformat(END))
                self.assertFalse(self.apply(conn, rev))
                self.assertEqual(self.ops.health.query(**scope), page)
                link = self.ops.integration.related(account_id=conn.account_id, entity_id=record.entity_id)
                self.assertEqual(link['channel_record']['channel_record_id'], rev.channel_record_id)
            ids.append(record.entity_id)
        self.assertNotEqual(*ids)
        reopened = bootstrap(self.root, demo_keys=True).operations(self.actor)
        self.assertEqual(reopened.health.query(entity='step_count', account_id='self').records[0].entity_id, ids[0])
        with self.assertRaises(HealthError):
            reopened.integration.related(account_id='self', entity_id=ids[1])
        self.output = IntegrationResult('fixture', 'v1', (), 'deleted')
        self.apply(self.b, self.revision(self.b, 3))
        self.assertFalse(reopened.health.query(**scope).records)
        self.assertEqual(reopened.health.query(entity='step_count').records[0].entity_id, ids[0])

    def test_P2(self):
        for target, expected in [('self', self.actor), (self.owner, self.owner)]:
            result = self.ops.health.profile(account_id=target)
            if not isinstance(result, dict):
                result = asdict(result)
            self.assertTrue({'account_id', 'data_revision', 'profile', 'fields'} <= result.keys())
            self.assertEqual(result['account_id'], expected)
            self.assertEqual(result['data_revision'], self.ops.health.query(account_id=target).data_revision)
        with self.assertRaises(HealthError):
            self.runtime.operations().health.profile(account_id=self.owner)
