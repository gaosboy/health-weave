import json
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from core.bootstrap import bootstrap
from core.applications.commands import run_analysis
from core.applications.api import handle
from core.applications.skill import run
from core.language.models import HealthError


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = bootstrap(self.tmp.name, demo_keys=True)
        self.dad = self.runtime.operations().accounts.create('Dad')
        self.ops = self.runtime.operations(self.dad.account_id)
        self.mom = self.ops.accounts.create('Mom')
        connection = self.ops.connections.connect('demo', account_id=self.mom.account_id)
        self.start, self.end = '2026-01-01T00:00:00Z', '2026-01-04T00:00:00Z'
        self.ops.sync.run(account_id=self.mom.account_id, connection_id=connection.connection_id, start=self.start, end=self.end)

    def analyze(self, **kwargs):
        return run_analysis(self.ops, self.runtime.paths, account_id=self.mom.account_id, start=self.start, end=self.end, **kwargs)

    def test_analysis_and_report_are_owned_versioned_and_cached(self):
        result = self.analyze()
        self.assertEqual(result['analysis']['values']['count'], 3)
        for key, value in [('min_steps', 60), ('mean_steps', 70), ('max_steps', 80)]:
            self.assertEqual(result['analysis']['values'][key], value)
            self.assertIn(f'<th>{key}</th><td>{value}', Path(result['path']).read_text())
        self.assertEqual(result['analysis']['actor_account_id'], self.dad.account_id)
        self.assertEqual(result['analysis']['account_id'], self.mom.account_id)
        path = Path(result['path'])
        self.assertTrue(path.is_relative_to(self.runtime.paths.output / self.mom.account_id))
        self.assertIn('Synthetic', path.read_text())
        self.assertFalse(result['cached'])
        self.assertTrue(self.analyze()['cached'])
        self.assertEqual(self.ops.health.query(account_id='self').records, ())

    def test_api_and_skill_share_public_results_and_reject_unknown_operations(self):
        request = {'operation': 'health.query', 'params': {'account_id': self.mom.account_id}}
        self.assertEqual(handle(self.ops, self.runtime.paths, request), run(self.ops, self.runtime.paths, request))
        result = handle(self.ops, self.runtime.paths, {'operation': '__dict__'})
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['code'], 'OPERATION_UNKNOWN')

    def test_failed_output_publish_does_not_leave_half_published_report(self):
        with patch('core.applications.common.output.os.replace', side_effect=OSError('disk full')):
            with self.assertRaises(HealthError):
                self.analyze()
        self.assertEqual(list(self.runtime.paths.output.rglob('report.html')), [])
        self.assertFalse(self.analyze()['cached'])

    def test_renderer_cannot_escape_owner_output_directory(self):
        with self.assertRaises(HealthError):
            self.analyze(renderer_id='../../private')
        self.assertEqual(list(self.runtime.paths.output.rglob('report.html')), [])

    def test_application_extensions_receive_a_fixed_snapshot(self):
        from core.applications.plugins import load_applications
        from core.applications.analyzers.summary import SummaryAnalyzer
        from core.applications.reports.html import HtmlReport

        class CustomAnalyzer(SummaryAnalyzer):
            analyzer_id, version = 'custom', '2'

        components = load_applications(analyzer_factories=[CustomAnalyzer], renderer_factories=[HtmlReport])
        result = self.analyze(analyzer_id='custom', components=components)
        self.assertEqual(result['analysis']['analyzer_id'], 'custom')
        self.assertEqual(result['analysis']['analyzer_version'], '2')

        class WrongOwner(CustomAnalyzer):
            def run(inner, request, queries):
                return replace(super().run(request, queries), account_id=self.dad.account_id)

        with self.assertRaises(HealthError) as error:
            self.analyze(analyzer_id='custom', components=({'custom': WrongOwner()}, components[1]))
        self.assertEqual(error.exception.code, 'INVALID_ANALYSIS')

    def test_data_changed_during_analysis_is_not_published(self):
        from core.applications.analyzers.summary import SummaryAnalyzer
        from core.applications.reports.html import HtmlReport

        class ConcurrentAnalyzer(SummaryAnalyzer):
            def run(inner, request, queries):
                result = super().run(request, queries)
                self.ops.sync.run(account_id=self.mom.account_id, source='all', start=self.start, end=self.end)
                return result

        with self.assertRaises(HealthError) as error:
            self.analyze(components=({'summary': ConcurrentAnalyzer()}, {'html': HtmlReport()}))
        self.assertEqual(error.exception.code, 'SNAPSHOT_EXPIRED')
        self.assertEqual(list(self.runtime.paths.output.rglob('report.html')), [])

    def test_cli_demo_restarts_and_reports_errors_as_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [sys.executable, '-m', 'core', '--runtime-dir', tmp]
            first = subprocess.run(command + ['demo'], capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
            result = json.loads(first.stdout)['result']
            self.assertEqual(result['analysis']['analysis']['values']['mean_steps'], 70)
            report = Path(result['analysis']['path'])
            self.assertTrue(report.is_file())
            query = subprocess.run(command + ['--actor', result['actor_account_id'], 'query', '--account', result['account_id']], capture_output=True, text=True)
            self.assertEqual(query.returncode, 0, query.stderr)
            self.assertEqual(len(json.loads(query.stdout)['result']['records']), 3)
            for args in [['sources'], ['--actor', result['actor_account_id'], 'accounts', 'list']]:
                listing = subprocess.run(command + args, capture_output=True, text=True)
                self.assertEqual(listing.returncode, 0, listing.stderr + listing.stdout)
                self.assertIsInstance(json.loads(listing.stdout)['result'], list)
            repeated = subprocess.run(command + ['demo'], capture_output=True, text=True)
            self.assertEqual(repeated.returncode, 0, repeated.stderr + repeated.stdout)
            self.assertEqual(json.loads(repeated.stdout)['result']['account_id'], result['account_id'])
            bad = subprocess.run(command + ['query'], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1)
            self.assertEqual(json.loads(bad.stdout)['error']['code'], 'CALLER_REQUIRED')
            self.assertNotIn('Traceback', bad.stderr)

    def test_purge_cleans_previous_output_locations_after_restart(self):
        custom = bootstrap(self.runtime.paths.root, output_dir='old-exports', demo_keys=True)
        report = run_analysis(custom.operations(self.dad.account_id), custom.paths,
                              account_id=self.mom.account_id, start=self.start, end=self.end)
        old_path = Path(report['path'])
        self.assertTrue(old_path.exists())
        reopened = bootstrap(self.runtime.paths.root, demo_keys=True)
        ops = reopened.operations(self.dad.account_id)
        connection = ops.connections.list(account_id=self.mom.account_id)[0]
        ops.data.purge_connection(connection.connection_id, account_id=self.mom.account_id)
        self.assertFalse(old_path.exists())
