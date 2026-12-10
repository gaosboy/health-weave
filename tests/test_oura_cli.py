import io
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen
from unittest.mock import patch

from core.bootstrap import bootstrap
from core.language.models import HealthError
from test_oura import Keys, Platform


class CallbackTests(unittest.TestCase):
    def server(self, complete=lambda **kwargs: 'saved'):
        from core.infrastructure.oauth_callback import OAuthCallback
        server = OAuthCallback(port=0, state='expected-state', complete=complete, path='/oura/callback')
        self.addCleanup(server.close)
        return server

    def fetch(self, server, query, path='/oura/callback'):
        try:
            with urlopen(f'http://localhost:{server.port}{path}?{query}', timeout=3) as response:
                return response.status, response.read().decode()
        except HTTPError as error:
            with error:
                return error.code, error.read().decode()

    def test_success_only_after_save_and_socket_is_released(self):
        saved = []
        def complete(**kwargs):
            saved.append(kwargs['code'])
            return 'confirmed'
        server = self.server(complete)
        responses = []
        thread = threading.Thread(target=lambda: responses.append(self.fetch(server, 'state=expected-state&code=synthetic-code')))
        thread.start()
        self.assertEqual(server.wait(timeout=2), 'confirmed')
        thread.join()
        self.assertEqual(saved, ['synthetic-code'])
        self.assertEqual(responses[0][0], 200)
        self.assertNotIn('synthetic-code', responses[0][1])
        port = server.port
        server.close()
        with socket.socket() as sock:
            self.assertNotEqual(sock.connect_ex(('127.0.0.1', port)), 0)

    def test_wrong_state_duplicate_fields_and_other_paths_do_not_consume_session(self):
        server = self.server()
        responses = []
        def browser():
            for query, path in [('state=wrong&code=x', '/oura/callback'),
                                ('state=%E4%B8%AD%E6%96%87&code=x', '/oura/callback'),
                                ('state=expected-state&code=x&code=y', '/oura/callback'),
                                ('state=expected-state&code=x', '/favicon.ico'),
                                ('state=expected-state&code=x', '/oura/callback')]:
                responses.append(self.fetch(server, query, path)[0])
        thread = threading.Thread(target=browser)
        thread.start()
        self.assertEqual(server.wait(timeout=3), 'saved')
        thread.join()
        self.assertEqual(responses, [400, 400, 400, 404, 200])

    def test_cloud_issuer_allowlist_still_rejects_foreign_issuer_bad_state_and_duplicate_iss(self):
        from core.infrastructure.oauth_callback import OAuthCallback
        modern = 'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous'
        saved, responses = [], []
        def complete(**values):
            saved.append(values)
            return 'confirmed'
        with OAuthCallback(port=0, state='expected-state', complete=complete, path='/oura/callback',
                           expected_issuers=('https://cloud.ouraring.com', modern)) as server:
            def browser():
                for params in (
                    {'state': 'expected-state', 'code': 'synthetic', 'iss': 'https://attacker.invalid'},
                    {'state': 'wrong-state', 'code': 'synthetic', 'iss': modern},
                    {'state': 'expected-state', 'code': 'synthetic', 'iss': [modern, modern]},
                    {'state': 'expected-state', 'code': 'synthetic', 'iss': modern},
                ):
                    responses.append(self.fetch(server, urlencode(params, doseq=True))[0])
            thread = threading.Thread(target=browser)
            thread.start()
            self.assertEqual(server.wait(timeout=3), 'confirmed')
            thread.join()
        self.assertEqual(responses, [400, 400, 400, 200])
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['issuer'], modern)

    def test_timeout_and_failed_save_never_show_success(self):
        server = self.server()
        with self.assertRaises(HealthError) as error:
            server.wait(timeout=0.01)
        self.assertEqual(error.exception.code, 'OAUTH_TIMEOUT')
        server.close()
        def fail(**kwargs):
            raise HealthError('KEY_UNAVAILABLE', 'Synthetic save failure')
        server = self.server(fail)
        responses = []
        thread = threading.Thread(target=lambda: responses.append(self.fetch(server, 'state=expected-state&code=x')))
        thread.start()
        with self.assertRaises(HealthError) as error:
            server.wait(timeout=2)
        thread.join()
        self.assertEqual(error.exception.code, 'KEY_UNAVAILABLE')
        self.assertEqual(responses[0][0], 400)
        self.assertNotIn('绑定成功', responses[0][1])


class WizardTests(unittest.TestCase):
    def test_cli_callback_path_defaults_and_legacy_override(self):
        from core.applications.cli.main import main, parser
        self.assertEqual(parser().parse_args(['oura', 'bind']).callback_path, '/callback')
        with tempfile.TemporaryDirectory() as root, patch('sys.stdin.isatty', return_value=True), \
                patch('core.applications.cli.oura.bind', return_value={'status': 'synthetic'}) as wizard, \
                patch('sys.stdout', io.StringIO()):
            self.assertEqual(main(['--runtime-dir', root, 'oura', 'bind', '--callback-path', '/oura/callback']), 0)
            self.assertEqual(wizard.call_args.kwargs['callback_path'], '/oura/callback')

    def test_wizard_can_use_explicit_previous_callback_path(self):
        from core.applications.cli.oura import bind
        from core.adapters.link.oura import OuraLink
        with tempfile.TemporaryDirectory() as root:
            runtime = bootstrap(root, key_store=Keys())
            account = runtime.operations().accounts.initialize()
            platform = Platform()
            runtime.engine.links['oura'] = OuraLink(runtime.paths, runtime.archive, request=platform)
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                port = probe.getsockname()[1]
            answers = iter(['y', 'synthetic-client', '', 'y'])
            threads, redirects = [], []
            def open_browser(url):
                query = parse_qs(urlsplit(url).query)
                redirects.append(query['redirect_uri'][0])
                callback = query['redirect_uri'][0] + '?' + urlencode({'state': query['state'][0], 'code': 'synthetic-code'})
                thread = threading.Thread(target=lambda: urlopen(callback, timeout=3).close())
                thread.start()
                threads.append(thread)
                return True
            result = bind(runtime, account_id='self', port=port, timeout=3, callback_path='/oura/callback',
                read=lambda _: next(answers), secret=lambda _: 'synthetic-secret', write=lambda _: None,
                open_browser=open_browser, pause=lambda _: None)
            for thread in threads:
                thread.join()
            self.assertEqual(result.account_id, account.account_id)
            self.assertEqual(redirects, [f'http://localhost:{port}/oura/callback'])
            self.assertEqual(platform.calls[0][1]['redirect_uri'], redirects[0])

    def test_wizard_selects_family_owner_and_uses_temporary_listener(self):
        from core.applications.cli.oura import bind
        from core.adapters.link.oura import OuraLink
        with tempfile.TemporaryDirectory() as root:
            runtime = bootstrap(root, key_store=Keys())
            primary = runtime.operations().accounts.initialize()
            family = runtime.operations(primary.account_id).accounts.create('Family')
            runtime.engine.links['oura'] = OuraLink(runtime.paths, runtime.archive, request=Platform())
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                port = probe.getsockname()[1]
            # A previously saved modern setting must not silently keep a new
            # user-choice binding on the old default server.
            runtime.operations(primary.account_id).authorization.prepare('oura', account_id=family.account_id,
                client_id='synthetic-client', client_secret='synthetic-secret',
                redirect_uri=f'http://localhost:{port}/oura/callback', authorization_server='modern')
            answers = iter(['', '', 'y'])
            output = io.StringIO()
            browsers = []
            redirects = []
            responses = []
            def open_browser(url):
                self.assertEqual(urlsplit(url).netloc, 'cloud.ouraring.com')
                query = parse_qs(urlsplit(url).query)
                self.assertNotIn('scope', query)
                redirects.append(query['redirect_uri'][0])
                callback = query['redirect_uri'][0] + '?' + urlencode({'state': query['state'][0], 'code': 'synthetic-code',
                    'iss': 'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous'})
                def visit():
                    try:
                        with urlopen(callback, timeout=3) as response:
                            responses.append(response.status)
                    except HTTPError as error:
                        with error:
                            responses.append(error.code)
                thread = threading.Thread(target=visit)
                thread.start()
                browsers.append(thread)
                return True
            result = bind(runtime, actor=None, account_id=family.account_id, port=port,
                          timeout=3,
                          read=lambda prompt: next(answers), secret=lambda prompt: 'synthetic-secret',
                          write=lambda value: output.write(str(value) + '\n'),
                          open_browser=open_browser, pause=lambda seconds: None)
            for thread in browsers:
                thread.join()
            self.assertEqual(result.account_id, family.account_id)
            self.assertEqual(redirects, [f'http://localhost:{port}/callback'])
            self.assertEqual(responses, [200])
            self.assertIn('5', output.getvalue())
            self.assertNotIn('synthetic-secret', output.getvalue())
            self.assertEqual(runtime.operations(primary.account_id).connections.list(), [])

    def test_noninteractive_binding_fails_without_reading_credentials(self):
        from core.applications.cli.main import main
        with tempfile.TemporaryDirectory() as root, patch('sys.stdin.isatty', return_value=False), patch('builtins.input', side_effect=AssertionError('must not read')):
            output = io.StringIO()
            with patch('sys.stdout', output):
                code = main(['--runtime-dir', root, 'oura', 'bind'])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(output.getvalue())['error']['code'], 'INTERACTIVE_TERMINAL_REQUIRED')

    def test_packaged_guide_can_be_exported_without_runtime_or_keys(self):
        from core.applications.cli.oura import guide
        with tempfile.TemporaryDirectory() as root:
            result = guide(Path(root), open_browser=lambda url: False)
            html = Path(result['path']).read_text()
            self.assertIn('Client ID', html)
            self.assertIn('localhost:8765/callback', html)
            self.assertNotIn('http://127.0.0.1:', html)

    def test_countdown_cancellation_releases_socket_and_cancels_session(self):
        from core.applications.cli.oura import bind
        from contextlib import closing
        import sqlite3
        with tempfile.TemporaryDirectory() as root:
            runtime = bootstrap(root, key_store=Keys())
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                port = probe.getsockname()[1]
            answers = iter(['y', 'synthetic-client', '', 'y'])
            def cancel(seconds):
                raise KeyboardInterrupt()
            with self.assertRaises(KeyboardInterrupt):
                bind(runtime, account_id='self', port=port, read=lambda prompt: next(answers),
                     secret=lambda prompt: 'synthetic-secret', write=lambda value: None,
                     open_browser=lambda url: self.fail('browser must not open'), pause=cancel)
            with socket.socket() as sock:
                self.assertNotEqual(sock.connect_ex(('127.0.0.1', port)), 0)
            with closing(sqlite3.connect(Path(root) / 'data/providers/oura/auth.sqlite3')) as db:
                self.assertEqual(db.execute('SELECT status FROM sessions').fetchone()[0], 'cancelled')
