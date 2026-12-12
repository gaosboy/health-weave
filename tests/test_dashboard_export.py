from contextlib import redirect_stdout
import errno
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from core.applications.cli.main import main
from core.applications.dashboard import export_dashboard, project
from core.bootstrap import bootstrap
from core.language.health.entities import SignalSample, SignalSeries
from core.language.models import HealthRecord


class JournalTests(unittest.TestCase):
    def test_legacy_pages_and_embedded_owner(self):
        with tempfile.TemporaryDirectory() as root:
            runtime = bootstrap(root, demo_keys=True)
            name = '</script><script>attack()</script>'
            owner = runtime.operations().accounts.create(name).account_id
            ops = runtime.operations(owner)
            link = ops.connections.connect('demo')
            ops.sync.run(connection_id=link.connection_id, start='2026-01-01T00:00:00Z',
                         end='2026-01-04T00:00:00Z')
            first = ops.health.query(entity='legacy_observation', limit=2)
            last = ops.health.query(entity='legacy_observation', cursor=first.coverage['next_cursor'])
            self.assertEqual(len(first.records), 2)
            self.assertEqual(len(last.records), 1)
            self.assertIsNone(last.coverage['next_cursor'])
            result = export_dashboard(ops, runtime.paths, 'self', 'UTC')
            page = Path(result['path']).read_text()
            self.assertNotIn(name, page)
            data = json.loads(page.split('id="data">')[1].split('</script>')[0])
            self.assertEqual(data['owner'], name)
            self.assertEqual(sorted(r['metrics'][0][3] for r in data['rows']), [60, 70, 80])

    def test_sample_offset_crosses_dst_and_explicit_time_wins(self):
        series = SignalSeries('heart_rate', 'bpm', samples=(
            SignalSample(23*3600, 0), SignalSample(24*3600, timestamp='2026-03-08T07:00:00Z',
                                                  state='explicit_null')))
        record = HealthRecord('id', 'owner', 1, series, {}, 'signal_series',
                              start='2026-03-08T05:00:00Z', reporting_date='2026-03-07')
        zero, missing = project(record, ZoneInfo('America/New_York'))
        self.assertEqual(zero['day'], '2026-03-09')
        self.assertEqual(zero['metrics'][0][3], 0)
        self.assertEqual(missing['day'], '2026-03-08')
        self.assertEqual(missing['metrics'], [])
        self.assertIn('明确为空', missing['fields'][-1][1])

    def test_directory_sync_failure_restores_page_and_restart_can_refresh(self):
        with tempfile.TemporaryDirectory() as root:
            args = ['--runtime-dir', root, '--demo-keys']
            demo = json.loads(subprocess.check_output([sys.executable, '-m', 'core', *args, 'demo']))['result']
            args += ['--actor', demo['actor_account_id'], 'dashboard', '--account', demo['account_id'], '--timezone']
            path = Path(root).resolve() / 'output' / demo['account_id'] / 'dashboard' / 'index.html'
            sync = os.fsync
            observed = []

            def fail_directory(fd):
                if path.parent.exists() and os.path.samestat(os.fstat(fd), path.parent.stat()):
                    observed.append(path.read_bytes() if path.exists() else None)
                    raise OSError(errno.EIO, 'synthetic directory sync failure')
                sync(fd)

            def publish(zone):
                result = subprocess.check_output([sys.executable, '-m', 'core', *args, zone])
                self.assertEqual(json.loads(result)['result']['timezone'], zone)
                return path.read_bytes()

            for previous in (None, 'Asia/Shanghai'):
                with self.subTest(previous=previous):
                    old = publish(previous) if previous else None
                    observed.clear()
                    output = io.StringIO()
                    with patch('os.fsync', fail_directory), redirect_stdout(output):
                        self.assertEqual(main([*args, 'UTC']), 1)
                    response = json.loads(output.getvalue())
                    self.assertFalse(response['ok'])
                    self.assertEqual(response['error']['code'], 'RUNTIME_UNAVAILABLE')
                    self.assertTrue(observed)
                    self.assertIn(b'"timezone":"UTC"', observed[0])
                    self.assertEqual(list(path.parent.iterdir()), [path] if previous else [])
                    if previous:
                        self.assertEqual(path.read_bytes(), old)
                    self.assertEqual(publish('UTC'), observed[0])
                    self.assertEqual(list(path.parent.iterdir()), [path])
                    self.assertFalse(path.stat().st_mode & 0o077)
