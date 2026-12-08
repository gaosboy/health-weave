"""Synthetic regressions for the new-portal issuer and saved applications."""
import sqlite3
from contextlib import closing
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import unittest
import test_oura as fixture
from core.language.models import HealthError


class OuraServerTests(unittest.TestCase):
    setUp = fixture.OuraTests.setUp
    setup_ops = fixture.OuraTests.setup_ops
    prepare = fixture.OuraTests.prepare
    finish = fixture.OuraTests.finish
    def test_new_portal_uses_matching_authorization_and_token_server(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        url = urlsplit(session['authorization_url'])
        self.assertEqual((url.scheme, url.netloc, url.path),
                         ('https', 'moi.ouraring.com', '/oauth/v2/ext/oauth-authorize'))
        self.assertEqual(parse_qs(url.query)['scope'], ['personal'])
        self.finish(ops, session)
        self.assertEqual(self.platform.calls[0][0], 'https://moi.ouraring.com/oauth/v2/ext/oauth-token')

    def test_saved_application_reuses_secret_without_returning_it(self):
        ops = self.setup_ops()
        self.prepare(ops)
        apps = ops.authorization.applications('oura')
        self.assertEqual(len(apps), 1)
        self.assertNotIn('secret', apps[0])
        self.assertEqual(apps[0]['authorization_server'], 'modern')
        session = ops.authorization.prepare('oura', client_id=apps[0]['client_id'],
            redirect_uri='http://localhost:8765/oura/callback')
        self.finish(ops, session)
        self.assertEqual(ops.connections.list()[0].source, 'oura')

    def test_wrong_callback_issuer_is_rejected_before_code_exchange(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        with self.assertRaises(HealthError) as caught:
            ops.authorization.complete('oura', session['session_id'], state=state, code='synthetic',
                                       issuer='https://attacker.invalid')
        self.assertEqual(caught.exception.code, 'OAUTH_ISSUER_INVALID')
        self.assertEqual(self.platform.calls, [])
        ops.authorization.complete('oura', session['session_id'], state=state, code='synthetic',
            issuer='https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous')
        self.assertEqual(len(ops.connections.list()), 1)

    def test_legacy_mode_is_pinned_even_when_same_app_starts_modern_session(self):
        ops = self.setup_ops()
        old = ops.authorization.prepare('oura', client_id='synthetic-client', client_secret='synthetic-secret',
            redirect_uri='http://localhost:8765/oura/callback', authorization_server='legacy')
        self.assertEqual(urlsplit(old['authorization_url']).netloc, 'cloud.ouraring.com')
        self.prepare(ops)
        self.finish(ops, old)
        self.assertEqual(self.platform.calls[0][0], 'https://api.ouraring.com/oauth/token')

    def test_existing_schema_one_sessions_retain_legacy_token_endpoint(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        store = self.link._store()
        # Drop only additive endpoint columns to reproduce the shipped schema 1.
        with store.connect() as db:
            for table in ('sessions', 'bindings', 'applications'):
                if 'authorization_server' in {r['name'] for r in db.execute('PRAGMA table_info('+table+')')}:
                    db.execute('ALTER TABLE '+table+' DROP COLUMN authorization_server')
        self.finish(ops, session)
        self.assertEqual(self.platform.calls[0][0], 'https://api.ouraring.com/oauth/token')
        apps = ops.authorization.applications('oura')
        self.assertEqual(apps[0]['authorization_server'], 'modern')

    def test_unsupported_database_version_is_not_migrated(self):
        ops = self.setup_ops()
        self.prepare(ops)
        store = self.link._store()
        with store.connect() as db:
            db.execute('ALTER TABLE sessions DROP COLUMN authorization_server')
            db.execute('UPDATE metadata SET version=999')
        with self.assertRaises(HealthError) as caught:
            self.link._store()
        self.assertEqual(caught.exception.code, 'SCHEMA_INCOMPATIBLE')
        with closing(sqlite3.connect(store.path)) as db:
            self.assertNotIn('authorization_server', {r[1] for r in db.execute('PRAGMA table_info(sessions)')})

    def test_unused_mistyped_secret_can_be_corrected_but_bound_secret_cannot(self):
        ops = self.setup_ops()
        old = ops.authorization.prepare('oura',client_id='synthetic-client',client_secret='mistyped',
            redirect_uri='http://localhost:8765/oura/callback')
        ops.authorization.cancel('oura',old['session_id'])
        session = self.prepare(ops)
        self.finish(ops,session)
        with self.assertRaises(HealthError) as caught:
            ops.authorization.prepare('oura',client_id='synthetic-client',client_secret='replacement',
                redirect_uri='http://localhost:8765/oura/callback')
        self.assertEqual(caught.exception.code,'APPLICATION_SECRET_MISMATCH')
        self.assertEqual(len(ops.connections.list()),1)
