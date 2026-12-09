import contextlib
import io
import json
import unittest
from unittest.mock import patch
from core.applications.cli.main import main, parser
import test_oura_sync as fixtures


class SyncCliTests(unittest.TestCase):
    setUp = fixtures.ChannelSyncTests.setUp
    def cli(self, *args):
        output = io.StringIO()
        with patch('core.applications.cli.main.bootstrap', return_value=self.runtime), contextlib.redirect_stdout(output):
            code = main(['--actor', self.ops.context.actor_account_id, *args])
        return code, json.loads(output.getvalue())
    def test_oura_cli_range_date_end_inclusive(self):
        code, result = self.cli('oura', 'sync', '--account', self.owner.account_id,
            '--mode', 'range', '--start', '2026-01-01', '--end', '2026-01-02', '--items', 'daily_activity')
        self.assertEqual(code, 0, result)
        self.assertEqual(self.link.calls[-1], ('daily_activity', '2026-01-01', '2026-01-03'))
    def test_generic_sync_full_and_incremental(self):
        code, result = self.cli('sync', '--account', self.owner.account_id, '--connection', self.conn.connection_id,
            '--mode', 'full', '--start', '2026-01-01', '--end', '2026-01-02', '--items', 'daily_activity')
        self.assertEqual(code, 0, result)
        code, result = self.cli('oura', 'sync', '--account', self.owner.account_id,
            '--mode', 'incremental', '--end', '2026-01-04', '--items', 'daily_activity')
        self.assertEqual(code, 0, result)
    def test_partial_run_exits_nonzero(self):
        self.link.fail_mapping = True
        code, result = self.cli('oura', 'sync', '--account', self.owner.account_id,
            '--start', '2026-01-01', '--end', '2026-01-02', '--items', 'daily_activity')
        self.assertEqual(code, 1)
        self.assertEqual(result['result']['status'], 'partial')
    def test_bind_items_parser(self):
        args = parser().parse_args(['oura', 'bind', '--items', 'daily_activity,sleep'])
        self.assertEqual(args.items, ['daily_activity', 'sleep'])

    def test_generic_sync_uses_existing_default_without_actor(self):
        self.ops.accounts.initialize(default_account_id=self.ops.context.actor_account_id)
        output = io.StringIO()
        with patch('core.applications.cli.main.bootstrap', return_value=self.runtime), contextlib.redirect_stdout(output):
            code = main(['sync', '--account', self.owner.account_id, '--source', 'oura',
                         '--start', '2026-01-01', '--end', '2026-01-02', '--items', 'daily_activity'])
        self.assertEqual(code, 0, output.getvalue())

    def test_interactive_health_consent_displays_selected_items_with_colors(self):
        from core.adapters.link.oura import OuraLink
        from core.applications.cli.oura import bind
        from core.language.models import HealthError
        self.runtime.engine.links['oura'] = OuraLink(self.runtime.paths, self.runtime.archive)
        self.ops.accounts.initialize(default_account_id=self.ops.context.actor_account_id)
        answers = iter(['y', 'synthetic-client', '', 'n'])
        written = []
        with patch.dict('os.environ', {'TERM': 'xterm'}, clear=True), patch('sys.stderr.isatty', return_value=True):
            with self.assertRaises(HealthError) as error:
                bind(self.runtime, actor=self.ops.context.actor_account_id, account_id='self', items=('sleep',),
                     read=lambda _: next(answers), secret=lambda _: 'synthetic-secret', write=written.append)
        self.assertEqual(error.exception.code, 'OAUTH_CANCELLED')
        self.assertTrue(any('sleep' in line for line in written))
