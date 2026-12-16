"""Default evaluator wiring for a stdlib HTTP server and private bearer file."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Queue
from socketserver import BaseServer
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from core.applications.cli.main import main
from core.infrastructure.keys import SystemKeyStore


@contextmanager
def serve(runtime, actor):
    token_file = runtime.paths.root / str(uuid4())
    args = json.loads(os.getenv('AH_ARGS', '["--port","0","--token-file","{file}"]'))
    command = ['--runtime-dir', str(runtime.paths.root), '--actor', actor,
               'apple-health', 'serve', *(s.replace('{file}', str(token_file)) for s in args)]
    ready = Queue()
    original = BaseServer.serve_forever

    def listen(server, *args, **kwargs):
        ready.put(server)
        return original(server, *args, **kwargs)

    def launch():
        try:
            main(command)
        finally:
            ready.put(None)

    with patch.object(SystemKeyStore, 'get', new=runtime.archive.keys.get):
        with patch.object(BaseServer, 'serve_forever', listen):
            thread = Thread(target=launch, daemon=True)
            thread.start()
            server = ready.get(timeout=10)
        if server is None:
            raise RuntimeError('CLI did not start a local receiver')
        try:
            host, port = server.server_address[:2]
            if host != '127.0.0.1' or token_file.stat().st_mode & 0o077:
                raise RuntimeError('Expected loopback and a private bearer file')
            token = token_file.read_text().strip()
            if not token:
                raise RuntimeError('Missing synthetic bearer')
            yield port, token
        finally:
            server.shutdown()
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError('Receiver did not stop')


def part(index, total, checksum, encoded):
    names = os.getenv('AH_PART_FIELDS', 'index,total,sha256,data').split(',')
    return dict(zip(names, (index, total, checksum, encoded), strict=True))
