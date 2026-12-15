"""Synthetic committed revisions at the real Engine transaction boundary."""
from datetime import datetime, timedelta
from itertools import count
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from core.bootstrap import bootstrap
from core.engine.channel_sync import ChannelSyncService
from core.language.channel import ChannelRevision
from core.language.health import entities as e
from core.language.integration import IntegrationResult
from core.language.models import HealthError

BASE = datetime.fromisoformat('2026-02-01T23:00:00+08:00')


class SyntheticChannel:
    def __enter__(self):
        self.temp = TemporaryDirectory()
        runtime = bootstrap(self.temp.name, demo_keys=True)
        actor = runtime.operations().accounts.create('A').account_id
        ops = runtime.operations(actor)
        self.owners = actor, ops.accounts.create('B').account_id
        self.connections = {x: ops.connections.connect('demo', account_id=x) for x in self.owners}
        self.second = ops.connections.connect('demo', account_id=self.owners[1], external_account_ref='second')
        self.sequence = count(1)
        self.heads, self.results, self.queue = {}, {}, {}
        self.restart()
        return self

    def __exit__(self, *args):
        self.temp.cleanup()

    def restart(self):
        self.runtime = bootstrap(self.temp.name, demo_keys=True)
        engine = self.runtime.engine
        engine.links['demo'] = SimpleNamespace(describe=lambda: {'channel_model': True}, channel_store=lambda: self)
        engine.integrators['demo'] = SimpleNamespace(
            version='synthetic1', integrate=lambda rev, ctx: self.results[rev.revision_id])
        self.ops = self.runtime.operations(self.owners[0])

    def current(self, conn, after, limit, items):
        return sorted((r for r in self.heads.values() if r.connection_id == conn.connection_id
                       and r.revision_id > after), key=lambda r: r.revision_id)[:limit]

    def pending(self, conn, after, limit):
        return [r for r in self.queue.values() if r.connection_id == conn.connection_id
                and r.revision_id > after][:limit]

    def pending_count(self, conn):
        return len(self.pending(conn, 0, len(self.queue)))

    def acknowledge(self, conn, revision_id):
        self.queue.pop(revision_id, None)

    def recover_pages(self, conn, guard):
        return ()

    def coverage_entries(self, conn):
        return []

    def purge(self, conn):
        self.heads = {k: r for k, r in self.heads.items() if r.connection_id != conn.connection_id}

    def replay(self, owner):
        self.runtime.engine.integrators['demo'].version = 'synthetic2'
        result = self.ops.integration.reintegrate(account_id=owner)
        if result['status'] != 'succeeded':
            raise AssertionError(result)

    def submit(self, owner, key, *outputs, profile=(), conn=None, disposition='mapped'):
        conn = conn or self.connections[owner]
        n = next(self.sequence)
        revision = ChannelRevision(owner, conn.connection_id, 'fixture', key, n, n, {}, 'archive', 'a' * 64, n)
        self.results[n] = IntegrationResult('test', 'v1', outputs, disposition, profile)
        self.heads[revision.channel_record_id] = self.queue[n] = revision
        ChannelSyncService(self.runtime.engine)._integrate(conn, revision, self)

    def measure(self, owner, key, field, value, end, **options):
        if field in ('height_m', 'weight_kg'):
            kind = 'body_height' if field == 'height_m' else 'body_weight'
            item = e.Projection('measurement', kind, e.decode_payload(kind, {field: value}), end)
            self.submit(owner, key, item, **options)
        else:
            item = e.ProfileField(field, value, end, e.PROFILE_UNITS[field])
            self.submit(owner, key, profile=(item,), **options)

    def interval(self, owner, key, stage, start, end, source='X', sleep_id=None, **options):
        if stage == 'in_bed':
            kind, payload = 'sleep', e.Sleep('in_bed')
        else:
            kind = 'sleep_stage_interval'
            payload = e.SleepStageInterval(stage, stage, 'test', None, (end-start)*60)
        times = [(BASE + timedelta(minutes=n)).isoformat() for n in (start, end)]
        self.submit(owner, key, e.Projection('item', kind, payload, *times, native_source=source,
                                           sleep_id=sleep_id), **options)

    def remove(self, owner, key):
        self.submit(owner, key, disposition='deleted')


class UnifiedHealthTests(unittest.TestCase):
    def test_recovery_and_rebuild(self):
        with SyntheticChannel() as h:
            a, b = h.owners
            h.measure(b, 'weight', 'weight_kg', 65, BASE.isoformat(), conn=h.second)
            h.measure(b, 'weight', 'weight_kg', 70, (BASE + timedelta(hours=1)).isoformat())
            h.interval(b, 'bed', 'in_bed', 0, 60)
            h.interval(b, 'first', 'deep', 0, 30)
            def event():
                return h.ops.health.query(entity='sleep', account_id=b).records[0]
            before = event()
            with h.runtime.repository.connect() as db:
                db.execute("""CREATE TRIGGER stop BEFORE INSERT ON channel_integration_receipts
                            BEGIN SELECT RAISE(ABORT,'test'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                h.interval(b, 'last', 'awake', 30, 60)
            self.assertEqual(event(), before)
            with h.runtime.repository.connect() as db:
                db.execute('DROP TRIGGER stop')
            h.restart()
            self.assertEqual(h.ops.sync.recover(account_id=b)['status'], 'succeeded')
            self.assertEqual(event().payload.total_sleep_seconds, 1800)
            h.replay(b)
            h.ops.integration.rebuild(account_id=b)
            self.assertEqual(event().entity_id, before.entity_id)
            self.assertEqual(h.ops.health.profile(account_id=b)['profile']['weight_kg'], 70)
            h.ops.data.purge_connection(h.connections[b].connection_id, account_id=b)
            self.assertEqual(h.ops.health.profile(account_id=b)['profile']['weight_kg'], 65)
            self.assertFalse(h.ops.health.query(entity='sleep', account_id=b).records)
            self.assertIsNone(h.ops.health.profile(account_id=a)['profile']['weight_kg'])

    def test_ambiguity_conflict_and_scope(self):
        with SyntheticChannel() as h:
            a, b = h.owners
            h.interval(a, 'one', 'in_bed', 0, 60)
            def first():
                return next(r for r in h.ops.health.query(entity='sleep').records if r.payload.in_bed_seconds == 3600)
            identity = first().entity_id
            h.interval(a, 'stage', 'deep', 10, 20)
            self.assertEqual(first().payload.observed_asleep_seconds, 600)
            h.interval(a, 'two', 'in_bed', 5, 40)
            self.assertFalse(first().payload.stage_ids)
            h.interval(a, 'stage', 'deep', 10, 20, sleep_id=identity)
            self.assertEqual(first().payload.observed_asleep_seconds, 600)
            h.remove(a, 'two')
            h.interval(a, 'awake', 'awake', 15, 25)
            self.assertEqual(first().payload.conflict_seconds, 300)
            with self.assertRaises(HealthError):
                h.interval(b, 'stage', 'deep', 10, 20, sleep_id=identity)
            self.assertFalse(h.ops.health.query(account_id=b, entity='sleep_stage_interval').records)

    def test_characteristic_evidence(self):
        with SyntheticChannel() as h:
            a, _ = h.owners
            h.measure(a, 'sex', 'biological_sex', 'female', BASE.isoformat())
            for state in ('unknown', 'not_authorized', 'explicit_null'):
                item = e.ProfileField('biological_sex', None, BASE.isoformat(), state=state)
                h.submit(a, 'sex', profile=(item,))
                data = h.ops.health.profile()
                self.assertEqual(data['profile']['biological_sex'], None if state == 'explicit_null' else 'female')

    def test_pressure_members_and_detail_precedence(self):
        with SyntheticChannel() as h:
            a, _ = h.owners
            time = BASE.isoformat()
            pair = e.BloodPressure(120, 80, e.PressureMember('pair', 'sys', 'mmHg'),
                                   e.PressureMember('pair', 'dia', 'mmHg'))
            h.submit(a, 'pair', e.Projection('reading', 'blood_pressure', pair, time))
            record, = h.ops.health.query(entity='blood_pressure').records
            members = h.ops.integration.related(entity_id=record.entity_id)['pressure_members']
            self.assertEqual(len(members), 2)
            for key in ('sys', 'dia'):
                h.submit(a, key, disposition='channel_only')
            for member in members:
                back = h.ops.integration.related(channel_record_id=member['member_record_id'])
                self.assertEqual(back['pressure_members'][0]['entity_id'], record.entity_id)
            point = e.HeartRate('point', bpm=70, sample_group='g')
            summary = e.HeartRate('window_summary', mean_bpm=70, sample_group='g')
            h.submit(a, 'hr', e.Projection('point', 'heart_rate', point, time),
                     e.Projection('summary', 'heart_rate', summary, time, (BASE+timedelta(minutes=1)).isoformat()))
            self.assertEqual([r.payload for r in h.ops.health.query(entity='heart_rate').records], [point])

    def test_reported_sleep_and_assessment(self):
        with SyntheticChannel() as h:
            a, _ = h.owners
            start, end = '2026-03-08T01:30:00-05:00', '2026-03-08T03:30:00-04:00'
            h.submit(a, 'window', e.Projection('event', 'sleep', e.Sleep('reported', 'nap', total_sleep_seconds=900),
                                               start, end, native_source='X'))
            def event():
                return h.ops.health.query(entity='sleep').records[0]
            identity = event().entity_id
            self.assertEqual(event().payload.gap_seconds, 3600)
            h.submit(a, 'score', e.Projection('score', 'sleep_assessment',
                     e.SleepAssessment((e.Score('native', 'quality', 75),)), sleep_id=identity))
            self.assertEqual(len(event().payload.assessment_ids), 1)
            self.assertEqual(event().payload.total_sleep_seconds, 900)
            h.remove(a, 'score')
            self.assertFalse(event().payload.assessment_ids)
            self.assertEqual(event().entity_id, identity)

    def test_many_members_and_bounded_failure(self):
        from unittest.mock import patch
        with SyntheticChannel() as h:
            a, _ = h.owners
            h.interval(a, 'bed', 'in_bed', 0, 60)
            h.interval(a, 'elsewhere', 'in_bed', 120, 180)
            def events():
                return sorted(h.ops.health.query(entity='sleep').records, key=lambda r: r.start)
            unrelated = events()[1]
            stage = e.SleepStageInterval('core', 'core', 'test', None, 60)
            start, end = BASE.isoformat(), (BASE + timedelta(minutes=1)).isoformat()
            h.submit(a, 'series', *(e.Projection(str(i), 'sleep_stage_interval', stage, start, end,
                                                native_source='X') for i in range(1001)))
            first, other = events()
            self.assertEqual(other, unrelated)
            self.assertEqual(len(first.payload.stage_ids), 1001)
            self.assertEqual(first.payload.observed_asleep_seconds, 60)
            with patch('core.engine.sleep.LIMIT', 1001), self.assertRaises(HealthError):
                h.interval(a, 'late', 'rem', 1, 2)
            self.assertEqual(events(), [first, unrelated])
            self.assertEqual(h.pending_count(h.connections[a]), 1)
            h.ops.sync.recover()
            self.assertEqual(events()[0].payload.observed_asleep_seconds, 120)
            self.assertEqual(events()[1], unrelated)

    def test_measurement_shapes_and_ring_modes(self):
        with SyntheticChannel() as h:
            a, _ = h.owners
            start, end = BASE.isoformat(), (BASE + timedelta(hours=24)).isoformat()
            for entity, data in [('body_temperature', dict(celsius=36.6, site='oral')),
                                 ('oxygen_saturation', dict(ratio=.98)),
                                 ('respiratory_rate', dict(breaths_per_minute=16))]:
                point = e.decode_payload(entity, data)
                mean = e.decode_payload(entity, dict(data, aggregation='mean'))
                h.submit(a, entity, e.Projection('point', entity, point, start),
                         e.Projection('mean', entity, mean, start, end))
                with self.assertRaises(ValueError):
                    e.Projection('bad', entity, point, start, end)
            ring = e.ActivityRingSummary('energy', 'Asia/Shanghai', 0, 500, stand_hours=3, stand_goal_hours=12)
            h.submit(a, 'day', e.Projection('ring', 'activity_ring_summary', ring, start, end, '2026-02-01',
                     {'exercise_duration_seconds': 'explicit_null', 'exercise_duration_goal_seconds': 'unknown'}))
            h.restart()
            record, = h.ops.health.query(entity='activity_ring_summary').records
            self.assertEqual(record.payload, ring)
            self.assertEqual(record.field_states['exercise_duration_seconds'], 'explicit_null')
            for entity in ('body_temperature', 'oxygen_saturation', 'respiratory_rate'):
                self.assertEqual({r.payload.aggregation for r in h.ops.health.query(entity=entity).records},
                                 {'point', 'mean'})
            with self.assertRaises(ValueError):
                e.ActivityRingSummary('duration', 'UTC', move_energy_kcal=0)

    def test_sleep_source_state_survives_coverage_and_withdrawal(self):
        with SyntheticChannel() as h:
            _, b = h.owners
            start, end = BASE.isoformat(), (BASE + timedelta(minutes=10)).isoformat()
            key = 'total_sleep_seconds'

            def check(value, state, basis):
                event, = h.ops.health.query(account_id=b, entity='sleep').records
                info = h.ops.health.explain(event.entity_id, account_id=b)
                self.assertEqual(event.payload.total_sleep_seconds, value)
                self.assertEqual(event.field_states[key], state)
                self.assertEqual(info['field_states'][key], state)
                self.assertEqual(info['sleep']['total_basis'], basis)
                self.assertEqual(info['source_field_states'][key], source_state)
                return event.entity_id

            for source_state in ('unknown', 'explicit_null', 'not_reported', 'unreadable', 'present'):
                with self.subTest(source_state=source_state):
                    reported = 0 if source_state == 'present' else None
                    basis = 'reported' if reported is not None else 'not_reported'
                    window = e.Sleep('reported', 'main', total_sleep_seconds=reported)
                    h.submit(b, 'win', e.Projection('s', 'sleep', window, start, end,
                                                   field_states={key: source_state}, native_source='X'))
                    identity = check(reported, source_state, basis)
                    h.interval(b, 'stage', 'core', 0, 10, sleep_id=identity)
                    h.restart()
                    h.ops.integration.rebuild(account_id=b)
                    check(600 if reported is None else reported, 'present',
                          'coverage' if reported is None else 'reported')
                    h.remove(b, 'stage')
                    self.assertEqual(check(reported, source_state, basis), identity)

    def test_absolute_stage_offset_requires_resolved_window(self):
        with SyntheticChannel() as h:
            _, b = h.owners

            def stage(start, offset, source=None):
                times = [(BASE + timedelta(minutes=n)).isoformat() for n in (start, start + 10)]
                payload = e.SleepStageInterval('core', 'core', 'test', offset, 600)
                h.submit(b, 'orphan', e.Projection('s', 'sleep_stage_interval', payload, *times,
                                                  native_source=source))

            def offset():
                row, = h.ops.health.query(account_id=b, entity='sleep_stage_interval').records
                return row.payload.offset_seconds

            stage(0, 123)
            self.assertIsNone(offset())
            h.restart()
            h.replay(b)
            h.ops.integration.rebuild(account_id=b)
            self.assertIsNone(offset())
            h.interval(b, 'win', 'in_bed', 0, 60)
            stage(10, None, 'X')
            self.assertEqual(offset(), 600)
            stage(10, 600)
            self.assertIsNone(offset())
            window, = h.ops.health.query(account_id=b, entity='sleep').records
            self.assertFalse(window.payload.stage_ids)
            h.remove(b, 'win')
            self.assertIsNone(offset())
