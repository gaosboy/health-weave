import json
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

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
