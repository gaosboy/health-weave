"""Synthetic regressions for the new-portal issuer and saved applications."""
import sqlite3
import json
from contextlib import closing
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import unittest
import test_oura as fixture
from core.language.models import HealthError


class OuraServerTests(unittest.TestCase):
    setUp = fixture.OuraTests.setUp
    setup_ops = fixture.OuraTests.setup_ops
    def prepare(self, ops, owner='self'):
        return ops.authorization.prepare('oura', account_id=owner, client_id='synthetic-client',
            client_secret='synthetic-secret', redirect_uri='http://localhost:8765/oura/callback', authorization_server='modern')
    finish = fixture.OuraTests.finish
    def test_new_portal_uses_matching_authorization_and_token_server(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        url = urlsplit(session['authorization_url'])
        self.assertEqual((url.scheme, url.netloc, url.path),
                         ('https', 'moi.ouraring.com', '/oauth/v2/ext/oauth-authorize'))
        self.assertNotIn('scope', parse_qs(url.query, keep_blank_values=True))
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

    def test_cloud_entry_accepts_modern_issuer_without_changing_token_server(self):
        ops = self.setup_ops()
        session = ops.authorization.prepare('oura', client_id='synthetic-client', client_secret='synthetic-secret',
            redirect_uri='http://localhost:8765/callback')
        self.assertEqual(session['expected_issuer'], 'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous')
        self.assertEqual(set(session['expected_issuers']),
            {'https://cloud.ouraring.com', 'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous'})
        state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        for issuer in ('https://attacker.invalid', 'https://moi.ouraring.com.attacker.invalid/oauth/v2/ext/oauth-anonymous',
                       'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous/', ''):
            with self.subTest(issuer=issuer), self.assertRaises(HealthError) as error:
                ops.authorization.complete('oura', session['session_id'], state=state, code='synthetic-code', issuer=issuer)
            self.assertEqual(error.exception.code, 'OAUTH_ISSUER_INVALID')
        self.assertEqual(self.platform.calls, [])
        ops.authorization.complete('oura', session['session_id'], state=state, code='synthetic-code',
            issuer='https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous')
        self.assertEqual(len(ops.connections.list()), 1)
        self.assertEqual(self.platform.calls[0][0], 'https://api.ouraring.com/oauth/token')
        self.assertEqual(self.platform.calls[0][1]['redirect_uri'], 'http://localhost:8765/callback')

    def test_explicit_modern_session_does_not_accept_cloud_issuer(self):
        ops = self.setup_ops()
        session = self.prepare(ops)
        state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        with self.assertRaises(HealthError) as error:
            ops.authorization.complete('oura', session['session_id'], state=state, code='synthetic-code',
                issuer='https://cloud.ouraring.com')
        self.assertEqual(error.exception.code, 'OAUTH_ISSUER_INVALID')
        self.assertEqual(self.platform.calls, [])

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

    def test_modern_prefixed_grant_binds_and_preserves_wire_scopes(self):
        ops = self.setup_ops()
        platform = self.platform
        def modern(url, **values):
            result = platform(url, **values)
            if values.get('form'):
                result['scope'] = 'extapi:personal'
            return result
        self.link.request = modern
        session = self.prepare(ops)
        self.finish(ops, session)
        status = ops.authorization.status('oura')[0]
        self.assertEqual(status['requested_scopes'], '')
        self.assertEqual(status['granted_scopes'], 'extapi:personal')

    def test_legacy_authorization_leaves_scope_to_user(self):
        ops = self.setup_ops()
        session = ops.authorization.prepare('oura',client_id='synthetic-client',client_secret='synthetic-secret',
            redirect_uri='http://localhost:8765/oura/callback',authorization_server='legacy')
        self.assertNotIn('scope', parse_qs(urlsplit(session['authorization_url']).query, keep_blank_values=True))
        self.finish(ops,session)
        self.assertEqual(ops.authorization.status('oura')[0]['requested_scopes'],'')

    def test_scope_and_request_errors_are_not_reported_as_user_denial(self):
        ops = self.setup_ops()
        cases = [('invalid_scope','OAUTH_SCOPE_INVALID','failed'),
                 ('invalid_request','OAUTH_REQUEST_INVALID','failed'),
                 ('access_denied','OAUTH_DENIED','denied'),
                 ('unrecognized-secret-value','OAUTH_CALLBACK_FAILED','failed')]
        for upstream,expected,status in cases:
            with self.subTest(error=expected):
                session=self.prepare(ops)
                state=parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
                with self.assertRaises(HealthError) as caught:
                    ops.authorization.complete('oura',session['session_id'],state=state,error=upstream)
                self.assertEqual(caught.exception.code,expected)
                self.assertNotIn('unrecognized-secret-value',str(caught.exception))
                with self.link._store().connect() as db:
                    self.assertEqual(db.execute('SELECT status FROM sessions WHERE session_id=?',
                                                (session['session_id'],)).fetchone()[0],status)
        self.assertEqual(self.platform.calls,[])

    def test_requested_scope_is_pinned_to_original_session(self):
        ops=self.setup_ops()
        session=self.prepare(ops)
        # Record the actual request even if a later component release changes defaults.
        store=self.link._store()
        with store.connect() as db:
            db.execute("UPDATE sessions SET requested_scopes='personal' WHERE session_id=?",(session['session_id'],))
        self.finish(ops,session)
        self.assertEqual(ops.authorization.status('oura')[0]['requested_scopes'],'personal')

    def test_reauthorization_updates_requested_scope_and_preserves_connection(self):
        ops=self.setup_ops()
        first=ops.authorization.prepare('oura',client_id='synthetic-client',client_secret='synthetic-secret',
            redirect_uri='http://localhost:8765/oura/callback',authorization_server='legacy')
        with self.link._store().connect() as db:
            db.execute("UPDATE sessions SET requested_scopes='personal' WHERE session_id=?", (first['session_id'],))
        original=self.finish(ops,first)
        self.assertEqual(ops.authorization.status('oura')[0]['requested_scopes'], 'personal')
        self.finish(ops,self.prepare(ops))
        status=ops.authorization.status('oura')[0]
        self.assertEqual(status['connection_id'],original.connection_id)
        self.assertEqual(status['requested_scopes'],'')

    def test_application_auth_diagnostic_uses_only_fake_codes_and_never_saves_tokens(self):
        ops=self.setup_ops()
        self.prepare(ops)
        seen=[]
        def diagnose(url, *, form=None, token=None, client_auth=None):
            self.assertTrue(form['code'].startswith('health-weave-diagnostic-'))
            self.assertEqual(form['client_secret'],'synthetic-secret')
            self.assertIsNone(token)
            seen.append(client_auth)
            if client_auth=='client_secret_post':
                error=HealthError('OAUTH_TOKEN_CLIENT_INVALID','Safe client error')
                error.http_status=401
                raise error
            error=HealthError('OAUTH_TOKEN_GRANT_INVALID','Safe synthetic code error')
            error.http_status=400
            raise error
        self.link.request=diagnose
        before=ops.authorization.status('oura')
        result=ops.authorization.diagnose_application('oura',client_id='synthetic-client')
        self.assertEqual(seen,['client_secret_post','client_secret_basic'])
        self.assertEqual(result['results'][1]['error_code'],'OAUTH_TOKEN_GRANT_INVALID')
        self.assertEqual(result['results'][1]['http_status'],400)
        self.assertNotIn('synthetic-secret',json.dumps(result))
        self.assertEqual(ops.authorization.status('oura'),before)

    def test_secret_comparison_returns_only_match_and_never_calls_platform(self):
        ops=self.setup_ops()
        self.prepare(ops)
        self.assertEqual(ops.authorization.application_secret_matches('oura',client_id='synthetic-client',client_secret='synthetic-secret'),True)
        self.assertEqual(ops.authorization.application_secret_matches('oura',client_id='synthetic-client',client_secret='other'),False)
        self.assertEqual(self.platform.calls,[])

    def test_authorization_omits_scope_in_both_server_modes(self):
        ops = self.setup_ops()
        for server in ('modern', 'legacy'):
            with self.subTest(server=server):
                session = ops.authorization.prepare('oura', client_id='synthetic-client', client_secret='synthetic-secret',
                    redirect_uri='http://localhost:8765/oura/callback', authorization_server=server)
                query = parse_qs(urlsplit(session['authorization_url']).query, keep_blank_values=True)
                self.assertNotIn('scope', query)
                self.assertEqual(query['code_challenge_method'], ['S256'])
                self.assertTrue(query['state'][0])
                with self.link._store().connect() as db:
                    self.assertEqual(db.execute('SELECT requested_scopes FROM sessions WHERE session_id=?', (session['session_id'],)).fetchone()[0], '')

    def test_user_selected_grants_are_preserved_without_assuming_all(self):
        ops = self.setup_ops()
        platform = self.platform
        def selected(url, **values):
            result = platform(url, **values)
            if values.get('form'):
                self.assertNotIn('scope', values['form'])
                result['scope'] = 'extapi:personal extapi:daily'
            return result
        self.link.request = selected
        connection = self.finish(ops, self.prepare(ops))
        status = ops.authorization.status('oura')[0]
        self.assertEqual(status['requested_scopes'], '')
        self.assertEqual(status['scope_request_mode'], 'user_choice')
        self.assertEqual(status['granted_scopes'], 'extapi:personal extapi:daily')
        self.link._check_consent(connection, 'sleep')
        self.link._check_consent(connection, 'heartrate')
        self.assertEqual(ops.authorization.status('oura')[0]['granted_scopes'], 'extapi:personal extapi:daily')

    def test_unknown_grants_stay_unknown_under_user_choice(self):
        ops = self.setup_ops()
        connection = self.finish(ops, self.prepare(ops))
        status = ops.authorization.status('oura')[0]
        self.assertEqual(status['requested_scopes'], '')
        self.assertIsNone(status['granted_scopes'])
        self.link._check_consent(connection, 'heartrate')


    def test_default_authorization_matches_cloud_reference_and_token_pair(self):
        ops = self.setup_ops()
        session = ops.authorization.prepare('oura', client_id='synthetic-client', client_secret='synthetic-secret',
            redirect_uri='http://localhost:8765/callback')
        url = urlsplit(session['authorization_url'])
        self.assertEqual((url.scheme, url.netloc, url.path), ('https', 'cloud.ouraring.com', '/oauth/authorize'))
        query = parse_qs(url.query, keep_blank_values=True)
        self.assertEqual(set(query), {'response_type','client_id','redirect_uri','state','code_challenge','code_challenge_method'})
        self.assertEqual(query['code_challenge_method'], ['S256'])
        self.finish(ops, session)
        self.assertEqual(self.platform.calls[0][0], 'https://api.ouraring.com/oauth/token')
        form = self.platform.calls[0][1]
        self.assertEqual(form['redirect_uri'], query['redirect_uri'][0])
        import base64
        import hashlib
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'].encode()).digest()).rstrip(b'=').decode()
        self.assertEqual(query['code_challenge'], [challenge])

    def test_pkce_matches_rfc7636_and_oura_app_reference_flow(self):
        from unittest.mock import patch
        from urllib.parse import urlencode
        ops = self.setup_ops()
        verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'
        with patch('core.adapters.link.oura.secrets.token_urlsafe',
                   side_effect=lambda size: verifier if size == 64 else 'synthetic-state'):
            session = ops.authorization.prepare('oura', client_id='synthetic-client', client_secret='synthetic-secret',
                redirect_uri='http://localhost:8765/callback')
        expected = dict(response_type='code', client_id='synthetic-client', redirect_uri='http://localhost:8765/callback',
            state='synthetic-state', code_challenge='E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM', code_challenge_method='S256')
        self.assertEqual(session['authorization_url'], 'https://cloud.ouraring.com/oauth/authorize?' + urlencode(expected))
        self.finish(ops, session)
        self.assertEqual(self.platform.calls[0][1]['code_verifier'], verifier)

    def test_callback_paths_remain_loopback_only_and_exact(self):
        from core.adapters.link.oura import validate_redirect
        for path in ('/callback', '/oura/callback'):
            self.assertEqual(validate_redirect('http://localhost:8765' + path), 8765)
        for uri in ('https://localhost:8765/callback', 'http://example.invalid:8765/callback',
                    'http://localhost:0/callback', 'http://localhost:8765/callback/',
                    'http://localhost:8765/other', 'http://localhost:8765/callback?next=elsewhere',
                    'http://user@localhost:8765/callback', 'http://localhost:8765/callback#fragment'):
            with self.subTest(uri=uri), self.assertRaises(HealthError):
                validate_redirect(uri)
