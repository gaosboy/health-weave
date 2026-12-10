from contextlib import closing
import hashlib
import base64
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
from core.bootstrap import bootstrap
from core.language.models import HealthError


class Keys:
    demo_only = False
    def __init__(self):
        self.key = Fernet.generate_key()
    def get(self, name, *, create=False):
        return self.key


class Platform:
    def __init__(self):
        self.user = 'synthetic-user-1'
        self.calls = []
        self.fail_identity = False
    def __call__(self, url, *, form=None, token=None):
        self.calls.append((url, form, token))
        if form is not None:
            assert form['grant_type'] == 'authorization_code'
            assert len(form['code_verifier']) >= 43
            assert form['client_secret'] == 'synthetic-secret'
            return {'access_token': 'synthetic-access', 'refresh_token': 'synthetic-refresh',
                    'token_type': 'Bearer', 'expires_in': 86400}
        if self.fail_identity:
            raise HealthError('PLATFORM_UNAVAILABLE', 'Synthetic outage')
        return {'id': self.user, 'email': 'unused@example.invalid', 'weight': 70}


class OuraTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.keys, self.platform = Keys(), Platform()
        self.runtime = bootstrap(self.tmp.name, key_store=self.keys)

    def setup_ops(self):
        account = self.runtime.operations().accounts.initialize()
        from core.adapters.link.oura import OuraLink
        self.link = OuraLink(self.runtime.paths, self.runtime.archive, request=self.platform)
        self.runtime.engine.links['oura'] = self.link
        return self.runtime.operations(account.account_id)

    def prepare(self, ops, owner='self'):
        return ops.authorization.prepare('oura', account_id=owner, client_id='synthetic-client',
                                         client_secret='synthetic-secret', redirect_uri='http://localhost:8765/oura/callback')

    def finish(self, ops, session):
        state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        return ops.authorization.complete('oura', session['session_id'], account_id=session['account_id'], state=state, code='synthetic-code')

    def test_default_account_persists_and_existing_accounts_require_choice(self):
        first = self.runtime.operations().accounts.create('Primary')
        with self.assertRaises(HealthError) as error:
            self.runtime.operations().accounts.initialize()
        self.assertEqual(error.exception.code, 'DEFAULT_ACCOUNT_REQUIRED')
        selected = self.runtime.operations().accounts.initialize(default_account_id=first.account_id)
        self.assertEqual(selected, first)
        reopened = bootstrap(self.tmp.name, key_store=self.keys)
        self.assertEqual(reopened.operations().accounts.default(), first)

    def test_distinct_owners_keep_separate_grants_and_reauthorization_reuses_connection(self):
        ops = self.setup_ops()
        other = ops.accounts.create('Family')
        first = self.finish(ops, self.prepare(ops))
        self.platform.user = 'synthetic-user-2'
        second = self.finish(ops, self.prepare(ops, other.account_id))
        self.assertNotEqual(first.connection_id, second.connection_id)
        self.assertEqual([c.connection_id for c in ops.connections.list(account_id=other.account_id)], [second.connection_id])
        again = self.finish(ops, self.prepare(ops, other.account_id))
        self.assertEqual(again.connection_id, second.connection_id)
        self.assertEqual(ops.authorization.status('oura')[0]['connection_id'], first.connection_id)
        # Default resources include reporting dates: ambiguous instant ranges fail
        # planning without making a real health request through this OAuth-only double.
        with self.assertRaises(HealthError) as error:
            ops.sync.run(account_id=other.account_id, connection_id=second.connection_id,
                         start='2026-01-01T00:00:00Z', end='2026-01-02T00:00:00Z')
        self.assertEqual(error.exception.code, 'INVALID_RANGE')

    def test_uniqueness_in_both_directions_preserves_original_binding(self):
        ops = self.setup_ops()
        other = ops.accounts.create('Family')
        original = self.finish(ops, self.prepare(ops))
        with self.assertRaises(HealthError) as error:
            self.finish(ops, self.prepare(ops, other.account_id))
        self.assertEqual(error.exception.code, 'ACCOUNT_ALREADY_BOUND')
        self.platform.user = 'synthetic-user-2'
        with self.assertRaises(HealthError):
            self.finish(ops, self.prepare(ops))
        self.assertEqual(ops.connections.list()[0], original)

    def test_state_actor_scope_and_pkce_and_encryption(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        query = parse_qs(urlsplit(session['authorization_url']).query)
        self.assertNotIn('scope', query)
        self.assertEqual(query['code_challenge_method'], ['S256'])
        with self.assertRaises(HealthError):
            ops.authorization.complete('oura', session['session_id'], state='wrong', code='synthetic-code')
        other = ops.accounts.create('Other')
        with self.assertRaises(HealthError):
            self.runtime.operations(other.account_id).authorization.complete('oura', session['session_id'],
                state=query['state'][0], code='synthetic-code')
        self.finish(ops, session)
        form = self.platform.calls[0][1]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'].encode()).digest()).rstrip(b'=').decode()
        self.assertEqual(challenge, query['code_challenge'][0])
        path = Path(self.tmp.name) / 'data/providers/oura/auth.sqlite3'
        raw = path.read_bytes()
        for secret in [b'synthetic-secret', b'synthetic-access', b'synthetic-refresh', b'synthetic-code', b'unused@example.invalid']:
            self.assertNotIn(secret, raw)
        status = json.dumps(ops.authorization.status('oura'))
        self.assertNotIn('access_token', status)
        self.assertIsNone(ops.authorization.status('oura')[0]['granted_scopes'])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_saved_tokens_recover_without_reusing_authorization_code(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        self.platform.fail_identity = True
        with self.assertRaises(HealthError):
            self.finish(ops, session)
        self.assertEqual(ops.connections.list(), [])
        self.platform.fail_identity = False
        result = ops.authorization.recover('oura')
        self.assertEqual(len(result['connections']), 1)
        self.assertEqual(sum(form is not None for _, form, _ in self.platform.calls), 1)
        self.assertEqual(result['connections'][0].status, 'active')

    def test_demo_keys_cannot_authorize_real_source(self):
        runtime = bootstrap(Path(self.tmp.name) / 'demo', demo_keys=True)
        first = runtime.operations().accounts.initialize()
        with self.assertRaises(HealthError) as error:
            self.prepare(runtime.operations(first.account_id))
        self.assertEqual(error.exception.code, 'REAL_SOURCE_KEYS_REQUIRED')

    def test_core_commit_interruption_recovers_staged_binding(self):
        from unittest.mock import patch
        ops = self.setup_ops()
        session = self.prepare(ops)
        with patch.object(self.runtime.engine, '_confirm_authorization', side_effect=HealthError('SYNTHETIC_FAILURE', 'Synthetic failure')):
            with self.assertRaises(HealthError):
                self.finish(ops, session)
        self.assertEqual(ops.connections.list(), [])
        self.assertEqual(ops.authorization.status('oura')[0]['status'], 'pending')
        recovered = ops.authorization.recover('oura')
        self.assertEqual(len(recovered['connections']), 1)
        self.assertEqual(ops.authorization.status('oura')[0]['status'], 'active')
        self.assertEqual(ops.authorization.recover('oura')['connections'], [])

    def test_denial_expiry_and_cancel_do_not_exchange_tokens(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        with self.assertRaises(HealthError) as denied:
            ops.authorization.complete('oura', session['session_id'], state=state, error='access_denied')
        self.assertEqual(denied.exception.code, 'OAUTH_DENIED')
        session = self.prepare(ops)
        ops.authorization.cancel('oura', session['session_id'])
        with self.assertRaises(HealthError):
            self.finish(ops, session)
        session = self.prepare(ops)
        path = Path(self.tmp.name) / 'data/providers/oura/auth.sqlite3'
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('UPDATE sessions SET expires_at=0 WHERE session_id=?', (session['session_id'],))
        with self.assertRaises(HealthError):
            self.finish(ops, session)
        self.assertEqual(self.platform.calls, [])

    def test_scope_metadata_does_not_override_successful_identity_lookup(self):
        ops = self.setup_ops()
        original = self.platform
        def partial(url, **kwargs):
            result = original(url, **kwargs)
            if kwargs.get('form'):
                result['scope'] = 'daily'
            return result
        self.link.request = partial
        connection = self.finish(ops, self.prepare(ops))
        self.assertEqual(connection.source, 'oura')
        self.assertEqual(len(self.platform.calls), 2)
        self.assertEqual(ops.authorization.status('oura')[0]['granted_scopes'], 'daily')

    def test_generic_connect_cannot_leave_a_row_blocking_oauth(self):
        ops = self.setup_ops()
        family = ops.accounts.create('Family')
        with self.assertRaises(HealthError):
            ops.connections.connect('oura', account_id=family.account_id, external_account_ref='synthetic-user-1')
        self.assertEqual(ops.connections.list(account_id=family.account_id), [])
        self.finish(ops, self.prepare(ops))

    def test_recovery_preserves_newer_grant(self):
        ops = self.setup_ops()
        older = self.prepare(ops)
        self.platform.fail_identity = True
        with self.assertRaises(HealthError):
            self.finish(ops, older)
        self.platform.fail_identity = False
        self.finish(ops, self.prepare(ops))
        before = ops.authorization.status('oura')[0]['authorized_at']
        ops.authorization.recover('oura')
        self.assertEqual(ops.authorization.status('oura')[0]['authorized_at'], before)

    def test_stale_session_does_not_block_later_binding_recovery(self):
        ops = self.setup_ops()
        older = self.prepare(ops)
        self.platform.fail_identity = True
        with self.assertRaises(HealthError):
            self.finish(ops, older)
        # This test keeps both grants on one owner to reproduce stale session ordering.
        store = self.link._store()
        with store.connect() as db:
            row = db.execute('SELECT tokens FROM sessions WHERE session_id=?', (older['session_id'],)).fetchone()
            tokens = store.decrypt(row['tokens'])
            tokens['received_at'] = 0
            db.execute('UPDATE sessions SET tokens=? WHERE session_id=?', (store.encrypt(tokens), older['session_id']))
        self.platform.fail_identity = False
        from unittest.mock import patch
        with patch.object(self.runtime.engine, '_confirm_authorization', side_effect=HealthError('SYNTHETIC_FAILURE', 'Synthetic')):
            with self.assertRaises(HealthError):
                self.finish(ops, self.prepare(ops))
        result = ops.authorization.recover('oura')
        self.assertEqual(ops.authorization.status('oura')[0]['status'], 'active')

    def test_recovery_reports_expired_grant_and_confirms_later_saved_grant(self):
        ops = self.setup_ops()
        self.platform.fail_identity = True
        old, new = self.prepare(ops), self.prepare(ops)
        for session in (old, new):
            with self.assertRaises(HealthError):
                self.finish(ops, session)
        store = self.link._store()
        with store.connect() as db:
            row = db.execute('SELECT tokens FROM sessions WHERE session_id=?', (old['session_id'],)).fetchone()
            tokens = store.decrypt(row['tokens'])
            tokens['received_at'] = 0
            db.execute('UPDATE sessions SET tokens=? WHERE session_id=?', (store.encrypt(tokens), old['session_id']))
        self.platform.fail_identity = False
        result = ops.authorization.recover('oura')
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['errors'][0]['code'], 'AUTHORIZATION_EXPIRED')
        self.assertEqual(len(result['connections']), 1)
        self.assertEqual(ops.authorization.recover('oura')['status'], 'succeeded')

    def test_recovery_of_multiple_staged_authorizations_is_idempotent(self):
        from unittest.mock import patch
        ops = self.setup_ops()
        for _ in range(2):
            with patch.object(self.runtime.engine, '_confirm_authorization', side_effect=HealthError('SYNTHETIC_FAILURE', 'Synthetic')):
                with self.assertRaises(HealthError):
                    self.finish(ops, self.prepare(ops))
        result = ops.authorization.recover('oura')
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(len(result['connections']), 1)
        self.assertEqual(result['errors'], [])


    def test_identity_denial_still_prevents_binding_with_nonpersonal_scope_metadata(self):
        ops = self.setup_ops()
        original = self.platform
        def denied(url, **kwargs):
            if kwargs.get('form'):
                return {**original(url, **kwargs), 'scope': 'openid'}
            raise HealthError('OAUTH_FORBIDDEN', 'Synthetic identity endpoint refused access')
        self.link.request = denied
        with self.assertRaises(HealthError) as error:
            self.finish(ops, self.prepare(ops))
        self.assertEqual(error.exception.code, 'OAUTH_FORBIDDEN')
        self.assertEqual(ops.connections.list(), [])

    def test_bind_then_cli_sync_checks_actual_resource_access_despite_oidc_scope(self):
        import contextlib
        import io
        from unittest.mock import patch
        from core.applications.cli.main import main
        from core.adapters.link.oura.transport import RawResponse

        ops = self.setup_ops()
        original = self.platform
        self.link.request = lambda url, **kw: (
            {**original(url, **kw), 'scope': 'openid offline_access'}
            if kw.get('form') else original(url, **kw))
        self.finish(ops, self.prepare(ops))
        calls = []
        for status in (200, 403):
            with self.subTest(status=status):
                def transport(url, **kw):
                    calls.append(url)
                    return RawResponse(status, {}, b'{"data":[],"next_token":null}')
                self.link.transport = transport
                output = io.StringIO()
                with patch('core.applications.cli.main.bootstrap', return_value=self.runtime), contextlib.redirect_stdout(output):
                    code = main(['oura', 'sync', '--json', '--mode', 'range', '--start', '2026-01-01',
                                 '--end', '2026-01-01', '--items', 'daily_activity'])
                result = json.loads(output.getvalue())['result']
                self.assertEqual(code, 0 if status == 200 else 1, result)
                self.assertEqual(result['items'][0]['pages'], 1 if status == 200 else 0)
                self.assertEqual([error['code'] for error in result['errors']],
                                 [] if status == 200 else ['OURA_RESOURCE_FORBIDDEN'])
        self.assertEqual(len(calls), 2)
