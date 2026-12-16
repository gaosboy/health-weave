#!/usr/bin/env python3
"""Synthetic iOS upload sequence using a real, ephemeral CLI receiver."""
from contextlib import contextmanager
from hashlib import md5
from http.client import HTTPConnection
import json
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet

from core.adapters.link.apple_health.http import Server
from core.applications.cli.main import main
from core.bootstrap import bootstrap
from core.infrastructure.keys import SystemKeyStore
from core.language.models import HealthError


class Keys:
    def __init__(self):
        self.values = {}

    def get(self, name, *, create=False):
        if create and name not in self.values:
            self.values[name] = Fernet.generate_key()
        if name not in self.values:
            raise HealthError('KEY_UNAVAILABLE', 'Missing synthetic key')
        return self.values[name]


@contextmanager
def serve(runtime, actor):
    token_file = runtime.paths.root / str(uuid4())
    args = ['--runtime-dir', str(runtime.paths.root), '--actor', actor, 'apple-health',
            'serve', '--port', '0', '--token-file', str(token_file)]
    ready = Queue()
    original = Server.serve_forever

    def start(server):
        ready.put(server)
        original(server)

    with patch.object(SystemKeyStore, 'get', runtime.archive.keys.get), patch.object(Server, 'serve_forever', start):
        thread = Thread(target=main, args=(args,), daemon=True)
        thread.start()
        server = ready.get(timeout=10)
        try:
            assert server.server_address[0] == '127.0.0.1'
            assert token_file.stat().st_mode & 0o777 == 0o600
            yield server.server_port, token_file.read_text()
        finally:
            server.shutdown()
            thread.join(timeout=15)
            assert not thread.is_alive() and not token_file.exists()


def request(session, method, path, obj=None, expected=200):
    port, token = session
    body = json.dumps(obj, ensure_ascii=False).encode() if obj is not None else None
    headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
    if method == 'PUT':
        headers['X-Body-MD5'] = md5(body, usedforsecurity=False).hexdigest()
    client = HTTPConnection('127.0.0.1', port, timeout=30)
    try:
        client.request(method, '/v1/apple-health/' + path, body, headers)
        response = client.getresponse()
        result = json.loads(response.read())
        if response.status != expected:
            raise RuntimeError(f'Unexpected receiver status {response.status}')
        return result.get('data')
    finally:
        client.close()


def bind(session, owner, expected=201):
    return request(session, 'POST', 'account-bindings',
                   dict(account_id=owner, apple_user_id='synthetic.client'), expected)['connection_id']


def page(kind, name, data, **extra):
    start = '2026-01-01T00:00:00Z'
    record = dict(operation='upsert', uuid=str(uuid4()), start_date=start, end_date=start, data=data)
    record.update(extra)
    return dict(schema_version=1, resource=dict(kind=kind, type_identifier=name),
                selection=dict(kind='time', timezone='UTC', start=start, end='2026-01-02T00:00:00Z',
                               read_visibility='unknown'), terminal=True, records=[record])


def exercise():
    with TemporaryDirectory() as root:
        runtime = bootstrap(root, key_store=Keys())
        actor = runtime.operations().accounts.create('Operator').account_id
        ops = runtime.operations(actor)
        owner = ops.accounts.create('Synthetic owner').account_id
        with serve(runtime, actor) as session:
            accounts = request(session, 'GET', 'accounts')['accounts']
            assert owner in [a['account_id'] for a in accounts]
            connection = bind(session, owner)
            path = f'accounts/{owner}/streams/{uuid4()}'
            payload = page('quantity', 'HKQuantityTypeIdentifierBodyMass',
                           dict(quantity=dict(value=72, unit='kg'), count=1))
            payload['terminal'] = False
            receipt = request(session, 'PUT', path+'/pages/0', payload)['page']
            assert receipt['collection']['accepted_records'] == 1
            retry = request(session, 'PUT', path+'/pages/0', payload)['page']
            assert retry == dict(receipt, duplicate=True)
            request(session, 'PUT', path+'/pages/1', dict(payload, terminal=True, records=[]))
            assert request(session, 'GET', path)['stream']['state'] == 'completed'
            assert ops.health.profile(account_id=owner)['profile']['weight_kg'] == 72
        with serve(runtime, actor) as fresh:
            request((fresh[0], session[1]), 'GET', 'accounts', expected=401)
            assert bind(fresh, owner, 200) == connection
        print('Synthetic discovery, pairing, collection, replay, profile and restart checks passed.')


if __name__ == '__main__':
    exercise()
