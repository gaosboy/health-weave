import io
import os
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit, urlencode
from urllib.request import urlopen
from urllib.error import HTTPError

from core.bootstrap import bootstrap
from core.language.models import HealthError
from test_oura import Keys, Platform


class InteractionTests(unittest.TestCase):
    def test_callback_serves_repeats_and_idle_connections_without_replaying_code(self):
        from core.infrastructure.oauth_callback import OAuthCallback
        owner_thread = threading.get_ident()
        calls = []
        def save(**values):
            self.assertEqual(threading.get_ident(), owner_thread)
            calls.append(values)
            return 'saved'
        with OAuthCallback(port=0, state='test-state', complete=save, path='/oura/callback') as server:
            idle = socket.create_connection(('127.0.0.1', server.port), timeout=1)
            self.addCleanup(idle.close)
            url = f'http://localhost:{server.port}/oura/callback?state=test-state&code=synthetic'
            responses = []
            def browser():
                with urlopen(url, timeout=2) as response:
                    responses.append(response.read().decode())
            thread = threading.Thread(target=browser)
            thread.start()
            self.assertEqual(server.wait(timeout=1), 'saved')
            thread.join(2)
            self.assertFalse(thread.is_alive())
            with urlopen(url, timeout=1) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(len(calls), 1)
            self.assertNotIn('synthetic', responses[0])
            with self.assertRaises(HTTPError) as caught:
                urlopen(url.replace('code=synthetic', 'code=other'), timeout=1)
            caught.exception.close()
            self.assertEqual(caught.exception.code, 409)
        self.assertEqual(server.server.fileno(), -1)

    def test_wait_reports_remaining_time_and_timeout_releases_listener(self):
        from core.infrastructure.oauth_callback import OAuthCallback
        reports = []
        with OAuthCallback(port=0, state='test', complete=lambda **values: None) as server:
            with self.assertRaises(HealthError) as error:
                server.wait(timeout=0.03, report=reports.append)
            self.assertEqual(error.exception.code, 'OAUTH_TIMEOUT')
        self.assertTrue(reports)
        self.assertGreater(reports[0], 0)
        self.assertEqual(server.server.fileno(), -1)

    def test_terminal_colors_respect_tty_no_color_and_term(self):
        from core.applications.cli.oura import styled
        for tty, env, expected in [(True, {'TERM':'xterm'}, True),
                                   (True, {'NO_COLOR':'','TERM':'xterm'}, False),
                                   (True, {'TERM':'dumb'}, False), (False, {'TERM':'xterm'}, False)]:
            stream = io.StringIO()
            with patch.object(stream,'isatty',return_value=tty), patch.dict(os.environ, env, clear=True):
                rendered = styled('text','heading',stream=stream)
                self.assertEqual('\x1b[' in rendered, expected)
                self.assertIn('text',rendered)

    def test_wizard_reuses_saved_application_and_keeps_listener_during_shutdown(self):
        from core.applications.cli.oura import bind
        from core.adapters.link.oura import OuraLink
        with tempfile.TemporaryDirectory() as root:
            runtime = bootstrap(root, key_store=Keys())
            primary = runtime.operations().accounts.initialize()
            ops = runtime.operations(primary.account_id)
            runtime.engine.links['oura'] = OuraLink(runtime.paths, runtime.archive, request=Platform())
            with socket.socket() as probe:
                probe.bind(('127.0.0.1',0))
                port = probe.getsockname()[1]
            ops.authorization.prepare('oura',client_id='synthetic-client',client_secret='synthetic-secret',
                                      redirect_uri=f'http://localhost:{port}/oura/callback')
            answers = iter(['', '', 'y'])  # Saved app, redirect confirmation, consent.
            output, threads, callback = [], [], []
            def open_browser(url):
                query = parse_qs(urlsplit(url).query)
                callback.append(query['redirect_uri'][0]+'?'+urlencode(dict(state=query['state'][0],code='synthetic',
                     iss='https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous')))
                thread=threading.Thread(target=lambda:urlopen(callback[0],timeout=2).close())
                thread.start();threads.append(thread)
                return True
            def pause(seconds):
                if any('Closing the callback server in' in line for line in output):
                    with urlopen(callback[0],timeout=1) as response:
                        self.assertEqual(response.status,200)
            result=bind(runtime,account_id='self',port=port,read=lambda prompt:next(answers),
                secret=lambda prompt:self.fail('saved secret must not be requested'),write=output.append,
                open_browser=open_browser,pause=pause)
            for thread in threads:thread.join()
            self.assertEqual(result.account_id,primary.account_id)
            self.assertTrue(any('[1/3]' in line for line in output))
            self.assertTrue(any('[2/3]' in line for line in output))
            self.assertTrue(any('[3/3]' in line for line in output))
            self.assertTrue(any('Saved applications found' in line for line in output))
            self.assertEqual(sum('Closing the callback server in' in line for line in output),5)

    def test_wrong_issuer_does_not_consume_valid_callback(self):
        from core.infrastructure.oauth_callback import OAuthCallback
        expected='https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous'
        calls, responses = [], []
        with OAuthCallback(port=0,state='test',complete=lambda **v:calls.append(v) or 'saved',
                           expected_issuer=expected) as server:
            url=f'http://localhost:{server.port}/callback?'+urlencode(dict(state='test',code='synthetic'))
            def browser():
                try:
                    urlopen(url+'&'+urlencode(dict(iss='https://wrong.invalid')),timeout=2)
                except HTTPError as error:
                    with error: responses.append(error.code)
                with urlopen(url+'&'+urlencode(dict(iss=expected)),timeout=2) as response:
                    responses.append(response.status)
            thread=threading.Thread(target=browser)
            thread.start()
            self.assertEqual(server.wait(timeout=2),'saved')
            thread.join(2)
            self.assertFalse(thread.is_alive())
        self.assertEqual(responses,[400,200])
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]['issuer'],expected)

    def test_interrupt_during_shutdown_still_releases_listener(self):
        from core.infrastructure.oauth_callback import OAuthCallback
        server=OAuthCallback(port=0,state='test',complete=lambda **values:None)
        self.addCleanup(server.close)
        shutdown=server.server.shutdown
        attempts=[]
        def interrupt_once():
            attempts.append(True)
            if len(attempts)==1:
                raise KeyboardInterrupt()
            return shutdown()
        with patch.object(server.server,'shutdown',side_effect=interrupt_once):
            try:
                server.close()
            except KeyboardInterrupt:
                pass
            server.close()
        self.assertEqual(server.server.fileno(),-1)
        self.assertFalse(server._thread.is_alive())

    def test_scope_failure_page_exposes_safe_error_code_and_guidance(self):
        from core.infrastructure.oauth_callback import OAuthCallback
        def fail(**values):
            raise HealthError('OAUTH_SCOPE_INVALID','Requested Oura scope is not enabled; enable personal access and retry')
        responses=[]
        with OAuthCallback(port=0,state='test',complete=fail) as server:
            url=f'http://localhost:{server.port}/callback?state=test&error=invalid_scope&error_description=private-raw-text'
            def browser():
                try:urlopen(url,timeout=2)
                except HTTPError as error:
                    with error:responses.append(error.read().decode())
            thread=threading.Thread(target=browser);thread.start()
            with self.assertRaises(HealthError) as caught:server.wait(timeout=2)
            thread.join(2)
            self.assertEqual(caught.exception.code,'OAUTH_SCOPE_INVALID')
        self.assertIn('OAUTH_SCOPE_INVALID',responses[0])
        self.assertIn('权限',responses[0])
        self.assertNotIn('private-raw-text',responses[0])
        self.assertNotIn('绑定成功',responses[0])

    def test_secret_hint_masks_middle_and_short_inputs_completely(self):
        from core.applications.cli.oura import mask_secret
        self.assertEqual(mask_secret('abcd-sensitive-middle-wxyz'),'abcd-********-wxyz')
        for value in ('','a','12345678'):
            self.assertEqual(mask_secret(value),'********')

    def test_secret_can_be_reentered_and_only_confirmed_value_is_saved(self):
        from core.applications.cli.oura import bind
        from core.adapters.link.oura import OuraLink
        with tempfile.TemporaryDirectory() as root:
            runtime=bootstrap(root,key_store=Keys())
            account=runtime.operations().accounts.initialize()
            runtime.engine.links['oura']=OuraLink(runtime.paths,runtime.archive,request=Platform())
            answers=iter(['y','synthetic-client','r','','y'])
            candidates=iter(['abcd-wrong-value-wxyz','synthetic-secret'])
            output=[]
            with socket.socket() as probe:
                probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
            def stop(seconds):raise KeyboardInterrupt()
            with self.assertRaises(KeyboardInterrupt):
                bind(runtime,account_id='self',port=port,read=lambda prompt:next(answers),
                    secret=lambda prompt:next(candidates),write=output.append,pause=stop)
            ops=runtime.operations(account.account_id)
            self.assertTrue(ops.authorization.application_secret_matches('oura',client_id='synthetic-client',client_secret='synthetic-secret'))
            self.assertFalse(ops.authorization.application_secret_matches('oura',client_id='synthetic-client',client_secret='abcd-wrong-value-wxyz'))
            self.assertTrue(any('abcd-********-wxyz' in line for line in output))
            self.assertFalse(any('wrong-value' in line or 'synthetic-secret' in line for line in output))
