"""Check the test environment only. This does not implement any receiver route."""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import launcher
from core.bootstrap import bootstrap
from test_service import Keys


class Preflight(TestCase):
    def test_environment(self):
        class Probe(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        def start(args):
            path = Path(args[-1])
            path.touch(mode=0o600)
            path.write_text('fixture')
            with HTTPServer(('127.0.0.1', 0), Probe) as server:
                server.serve_forever()

        with TemporaryDirectory() as root, patch.object(launcher, 'main', start), patch.dict(
                'os.environ', AH_ARGS='["{file}"]'):
            rt = bootstrap(root, key_store=Keys())
            actor = rt.operations().accounts.create('Actor').account_id
            ops = rt.operations(actor)
            with launcher.serve(rt, actor) as (port, _):
                client = HTTPConnection('127.0.0.1', port, timeout=5)
                try:
                    client.request('GET', '/probe')
                    self.assertEqual(client.getresponse().status, 204)
                finally:
                    client.close()
                self.assertFalse(ops.health.query(entity='step_count').records)
                self.assertEqual(ops.health.profile()['account_id'], actor)
