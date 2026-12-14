"""Dashboard evaluation v1. Only synthetic, disposable runtimes."""
import contextlib
from dataclasses import asdict, replace
import fcntl
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from core.applications.cli.main import main
from core.bootstrap import bootstrap
from core.language.health import entities as e
from core.toolchain.operations import DeviceOperations, HealthOperations

DAY = '2026-03-09'
START = '2026-03-08T15:59:00Z'
END = '2026-03-08T16:01:00Z'
ATTACK = '晚安</script><img src=x onerror="window.evil=1">&雪'
SECRET = 'PRIVATE_ARCHIVE_5279'


def examples():
    score = e.Score('ring', 'sleep', 82)
    ref = e.SourceReference('ring', 'night', 'synthetic')
    return [
        e.Observation('temperature_deviation', -0.4, 'degC'),
        e.HealthProfile(height_m=1.73), e.CategoryEvent('mood', 'happy', '微笑'),
        e.CategoryInterval('rest', 'quiet', '安静'), e.SleepEpisode(total_sleep_duration=120),
        e.SleepStageInterval('deep', 'D', 'ring', 0, 90),
        e.SleepAssessment((score,), efficiency=0.87),
        e.WorkoutSession('walk', 44, 600, label='河边'),
        e.DailyActivity(steps=0, quantities=(e.NamedQuantity('goal', 17, 'm'),)),
        e.PhysiologicalCycle(steps=345), e.RecoveryAssessment((e.Score('ring', 'rest', None, state='pending'),)),
        e.WellbeingAssessment('stress', category='low'), e.MindfulnessSession('breathing', '平静'),
        e.Annotation(text=ATTACK), e.RestPeriod(start_date=DAY),
        e.SleepRecommendation(status='early', recommendation='提前休息'),
        e.HeartRate('window_summary', minimum_bpm=48, mean_bpm=63.5),
        e.HeartRateEstimate('resting', 48),
        e.SignalSeries('hrv', 'ms', samples=(
            e.SignalSample(0, 51), e.SignalSample(10, 67, timestamp=END),
            e.SignalSample(60, 73), e.SignalSample(75, state='explicit_null'))),
        e.MeasurementGroup('night', (ref,)), e.EntityRelation('contains', ref),
        e.DeviceSnapshot('test', hardware='蓝环'), e.DeviceObservation(0, False),
    ]


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.runtime = bootstrap(self.root, demo_keys=True)
        self.actor = self.runtime.operations().accounts.create('CallerOnly589').account_id
        self.ops = self.runtime.operations(self.actor)
        self.owner = self.ops.accounts.create('家人甲').account_id
        self.out = self.root / 'custom'
        self.path = self.out / self.owner / 'dashboard/index.html'
        self.args = ['--runtime-dir', str(self.root), '--demo-keys', '--output-dir', str(self.out)]
        self.command = ['--actor', self.actor, 'dashboard', '--account', self.owner, '--timezone', 'Asia/Shanghai']

    def legacy(self):
        self.conn = self.ops.connections.connect('demo', account_id=self.owner).connection_id
        result = self.ops.sync.run(account_id=self.owner, connection_id=self.conn,
                                   start='2026-01-01T00:00:00Z', end='2026-01-04T00:00:00Z')
        self.assertEqual(result['status'], 'succeeded')
        self.legacy_ids = {r.entity_id for r in self.ops.health.query(account_id=self.owner).records}
        self.assertEqual(len(self.legacy_ids), 3)

    def mixed(self):
        self.legacy()
        kinds = {v: k for k, v in e.ENTITY_TYPES.items()}
        rows = examples()
        self.assertEqual(set(map(type, rows)), set(kinds))
        with self.runtime.repository.connect() as db:
            def add(key, payload, day=DAY, start=START, end=END, source='ring', states=None):
                db.execute('INSERT INTO channel_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                           (self.owner, self.conn, key, 'night', 1, 1, '1', 'test', '1', 'mapped', SECRET, 'hash'))
                evidence = dict(source=source, archive_id=SECRET, account_id=self.owner, connection_id=self.conn)
                db.execute('INSERT INTO unified_records VALUES(?,?,?,?,?,1,1,?,?,?,?,?,?)',
                           (key, self.owner, key, 'main', kinds[type(payload)], start, end, day,
                            json.dumps(asdict(payload)), json.dumps(states or {}),
                            json.dumps(dict(source=evidence, evidence=evidence))))

            for i, payload in enumerate(rows):
                states = {'active_energy_kcal': 'not_authorized'} if isinstance(payload, e.DailyActivity) else {}
                add(f'm{i}', payload, states=states)
            add('current', e.DeviceSnapshot('now', hardware='无日期环'), None, None, None)
            add('before', e.Observation('hrv', 49, 'ms'), None)
            add('after', e.Observation('hrv', 99, 'ms'), None, END, None)
            add('fallback', e.SignalSeries('hrv', 'ms', samples=(e.SignalSample(0, 88),)),
                DAY, None, None)
            add('steps', e.DailyActivity(steps=200, quantities=(e.NamedQuantity('goal', 31, 's'),)))
            add('scale', e.SleepAssessment((e.Score('ring', 'sleep', 4, maximum=5),)))
            for i, (src, method, context, agg) in enumerate([
                ('ring', 'a', 'rest', 'point'), ('watch', 'a', 'rest', 'point'),
                ('ring', 'b', 'rest', 'point'), ('ring', 'a', 'walk', 'point'),
                ('ring', 'a', 'rest', 'mean')]):
                add(f'hrv{i}', e.Observation('hrv', 101+i, 'ms', method, agg, context), source=src)
            for i in range(1001):
                add(f'a{i:04}', e.Annotation(text=f'标签{i:04}'))
                add(f'd{i:04}', e.DeviceObservation(0.5))
            db.execute('UPDATE accounts SET data_revision=data_revision+1 WHERE account_id=?', (self.owner,))
            db.commit()

    def cli(self, args=None, *, error=False, restart=False):
        argv = self.args + (self.command if args is None else args)
        if restart:
            run = subprocess.run([sys.executable, '-m', 'core', *argv], capture_output=True, text=True, timeout=90)
            code, output, err = run.returncode, run.stdout, run.stderr
        else:
            out, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(stderr):
                try:
                    code = main(argv)
                except SystemExit as exc:
                    code = exc.code
            output, err = out.getvalue(), stderr.getvalue()
        self.assertEqual(code, int(error), err[-250:] or output[:200])
        response = json.loads(output)
        self.assertIs(response['ok'], not error)
        if error:
            self.assertTrue(response['error']['code'])
            self.assertTrue(response['error']['message'])
            return response['error']
        return response['result']

    def published(self, result, day):
        page = self.ops.devices.query(account_id=self.owner, limit=1)
        for key in ('data_revision', 'coverage_revision'):
            self.assertEqual(result[key], getattr(page, key))
        self.assertIn(str(self.path), json.dumps(result))
        self.assertIn('Asia/Shanghai', json.dumps(result))
        self.assertIn(day, json.dumps(result))
        self.assertTrue(self.path.is_file())
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        for p in (self.path, self.path.parent):
            self.assertFalse(p.stat().st_mode & 0o077)
        page = self.path.read_text()
        self.assertTrue(page.strip())
        for forbidden in (SECRET, ATTACK, 'CallerOnly589'):
            self.assertNotIn(forbidden, page)

    def test_F0_fixture(self):
        self.mixed()
        types = set()
        for ops, prefix in ((self.ops.health, 'a'), (self.ops.devices, 'd')):
            ids = set()
            cursor = None
            while True:
                page = ops.query(account_id=self.owner, entity='all', cursor=cursor)
                self.assertEqual(page.account_id, self.owner)
                self.assertFalse(ids.intersection(r.entity_id for r in page.records))
                ids.update(r.entity_id for r in page.records)
                types.update(r.entity_type for r in page.records)
                cursor = page.coverage.get('next_cursor')
                if not cursor:
                    break
            self.assertTrue({f'{prefix}{i:04}' for i in range(1001)} <= ids)
        self.assertEqual(types, set(e.ENTITY_TYPES))

    def export_self(self):
        result = self.cli(['--actor', self.actor, 'dashboard'])
        path = self.out / self.actor / 'dashboard/index.html'
        self.assertTrue(path.is_file())
        self.assertIn(str(path), json.dumps(result))

    def test_N1_self_empty(self):
        self.export_self()
        self.assertFalse(self.path.exists())

    def test_N2_legacy_restart_purge(self):
        self.legacy()
        for restart in (False, True):
            self.published(self.cli(restart=restart), '2026-01-03')
        self.export_self()
        self.assertTrue(self.path.exists())
        self.ops.data.purge_connection(self.conn, account_id=self.owner)
        self.assertFalse(self.path.exists())
        self.assertTrue((self.out / self.actor / 'dashboard/index.html').exists())

    def test_N3_mixed(self):
        self.mixed()
        seen = {HealthOperations: set(), DeviceOperations: set()}
        calls = []
        def monitor(cls):
            original = cls.query
            def query(ops, **kw):
                page = original(ops, **kw)
                calls.append((ops.context.actor_account_id, page.account_id, kw.get('cursor')))
                seen[cls].update(r.entity_id for r in page.records)
                return page
            return patch.object(cls, 'query', query)
        with monitor(HealthOperations), monitor(DeviceOperations):
            result = self.cli()
        self.published(result, DAY)
        self.assertTrue(all(pair[:2] == (self.actor, self.owner) for pair in calls))
        self.assertTrue(any(c[-1] for c in calls))
        self.assertTrue(self.legacy_ids <= seen[HealthOperations])
        self.assertTrue({f'a{i:04}' for i in range(1001)} <= seen[HealthOperations])
        self.assertTrue({f'd{i:04}' for i in range(1001)} <= seen[DeviceOperations])
        self.assertTrue({f'm{i}' for i in range(len(e.ENTITY_TYPES))} <= set.union(*seen.values()))

    def test_N4_signal_latest(self):
        self.mixed()
        with self.runtime.repository.connect() as db:
            db.execute("UPDATE unified_records SET reporting_date='2026-03-07' WHERE reporting_date IS NOT NULL")
            db.execute("UPDATE unified_records SET active=0 WHERE entity_id='after'")
            db.execute('UPDATE accounts SET data_revision=data_revision+1 WHERE account_id=?', (self.owner,))
        self.published(self.cli(), DAY)
        result = self.cli(self.command[:-1]+['UTC'])
        self.assertIn('2026-03-08', json.dumps(result))

    def test_A1_inputs(self):
        for args in (['--actor', 'absent', 'dashboard'], self.command[:-1]+['Mars/Moon'],
                     self.command[:4]+['absent'], ['--runtime-dir', str(self.root/'empty'), 'dashboard']):
            with self.subTest(args=args):
                self.cli(args, error=True)
                self.assertFalse(list(self.out.rglob('index.html')))

    def test_A2_pages(self):
        self.mixed()
        self.published(self.cli(), DAY)
        old = self.path.read_bytes()
        for cls in (HealthOperations, DeviceOperations):
            for fault in ('account_id', 'data_revision', 'coverage_revision', 'timeout'):
                with self.subTest(query=cls.__name__, fault=fault):
                    original = cls.query
                    hit = []
                    def query(ops, **kw):
                        page = original(ops, **kw)
                        if kw.get('cursor'):
                            hit.append(True)
                            if fault == 'timeout':
                                raise TimeoutError()
                            value = self.actor if fault == 'account_id' else getattr(page, fault)+1
                            return replace(page, **{fault: value})
                        return page
                    with patch.object(cls, 'query', query):
                        self.cli(error=True)
                    self.assertTrue(hit)
                    self.assertEqual(old, self.path.read_bytes())
        self.published(self.cli(restart=True), DAY)

    def test_A3_publish(self):
        self.legacy()
        self.published(self.cli(), '2026-01-03')
        old = self.path.read_bytes()
        original = os.replace
        locked = []
        def fail(src, dst, *args, **kwargs):
            if Path(dst) == self.path:
                with (self.runtime.paths.data/'writer.lock').open('rb') as stream:
                    try:
                        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        locked.append(True)
                raise OSError('synthetic disk failure')
            return original(src, dst, *args, **kwargs)
        with patch('os.replace', fail), patch('os.rename', fail):
            self.cli(self.command[:-1]+['UTC'], error=True)
        self.assertTrue(locked)
        self.assertEqual(old, self.path.read_bytes())
        self.published(self.cli(restart=True), '2026-01-03')

    def test_A4_stale(self):
        self.legacy()
        self.published(self.cli(), '2026-01-03')
        for field in ('data_revision', 'coverage_revision'):
            with self.subTest(field=field):
                old = self.path.read_bytes()
                seen = set()
                updates = []

                def intercept(cls):
                    original = cls.query
                    def query(ops, **kw):
                        page = original(ops, **kw)
                        seen.add(cls)
                        if len(seen) == 2 and not updates:
                            with self.runtime.repository.connect() as db:
                                db.execute(f'UPDATE accounts SET {field}={field}+1 WHERE account_id=?', (self.owner,))
                            updates.append(getattr(page, field)+1)
                        return page
                    return patch.object(cls, 'query', query)

                with intercept(HealthOperations), intercept(DeviceOperations):
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        code = main(self.args + self.command)
                self.assertTrue(updates)
                reply = json.loads(out.getvalue())
                if code == 0:
                    self.assertEqual(reply['result'][field], updates[0])
                    self.published(reply['result'], '2026-01-03')
                else:
                    self.assertEqual(code, 1)
                    self.assertTrue(reply['error']['retryable'])
                    self.assertEqual(old, self.path.read_bytes())
                self.published(self.cli(restart=True), '2026-01-03')


if __name__ == '__main__':
    if sys.argv[1:] == ['--inspect']:
        case = Dashboard()
        try:
            case.setUp()
            case.mixed()
            for args in (case.command, case.command[:-1]+['UTC'], case.command[:3]):
                print(case.cli(args))
                input('Inspect the file, then press Return to continue. ')
        finally:
            case.doCleanups()
    else:
        unittest.main()
