"""Single-use refresh tests with temporary encrypted bindings and synthetic protocol."""
import tempfile
import time
import unittest
from urllib.parse import parse_qs, urlsplit
from cryptography.fernet import Fernet
from core.adapters.link.oura import OuraLink
from core.bootstrap import bootstrap
from core.language.models import HealthError


class Keys:
    demo_only=False
    def __init__(self): self.key=Fernet.generate_key()
    def get(self,name,*,create=False): return self.key


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.runtime=bootstrap(self.tmp.name,key_store=Keys()); self.calls=[]; self.fail=False
        def request(url, *, form=None, token=None):
            self.calls.append((url,form,token))
            if form:
                if form['grant_type']=='refresh_token' and self.fail: raise HealthError('PLATFORM_UNAVAILABLE','Synthetic ambiguous exchange')
                return dict(access_token='synthetic-rotated' if form['grant_type']=='refresh_token' else 'synthetic-first',refresh_token='synthetic-next',token_type='Bearer',expires_in=3600,scope='extapi:personal extapi:daily')
            return {'id':'synthetic-user'}
        self.link=OuraLink(self.runtime.paths,self.runtime.archive,request=request)
        session=self.link.prepare('actor','owner',client_id='synthetic-client',client_secret='synthetic-secret',redirect_uri='http://localhost:8765/oura/callback')
        state=parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        self.connection=self.link.complete('actor','owner',session['session_id'],state=state,code='synthetic-code',
            issuer='https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous')
        self.link.confirm(self.connection)
        with self.link._store().connect() as db: db.execute('UPDATE bindings SET expires_at=?',(time.time()-1,))
    def test_expired_refresh_saves_pair_and_uses_same_server(self):
        self.assertEqual(self.link._access_token(self.connection),'synthetic-rotated')
        self.assertEqual(self.link._access_token(self.connection),'synthetic-rotated')
        refresh=[c for c in self.calls if c[1] and c[1]['grant_type']=='refresh_token']
        self.assertEqual(len(refresh),1)
        self.assertEqual(refresh[0][0],'https://api.ouraring.com/oauth/token')
    def test_modern_binding_keeps_refresh_server_after_new_cloud_session(self):
        session = self.link.prepare('actor', 'owner', client_id='synthetic-client',
            client_secret='synthetic-secret', redirect_uri='http://localhost:8765/oura/callback',
            authorization_server='modern')
        state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        connection = self.link.complete('actor', 'owner', session['session_id'], state=state, code='synthetic-code')
        self.link.confirm(connection)
        cloud = self.link.prepare('actor', 'owner', client_id='synthetic-client',
            redirect_uri='http://localhost:8765/oura/callback')
        self.assertEqual(cloud['authorization_server'], 'legacy')
        with self.link._store().connect() as db:
            db.execute('UPDATE bindings SET expires_at=?', (time.time() - 1,))
        self.assertEqual(self.link._access_token(connection), 'synthetic-rotated')
        refresh = [call for call in self.calls if call[1] and call[1]['grant_type'] == 'refresh_token']
        self.assertEqual(len(refresh), 1)
        self.assertEqual(refresh[0][0], 'https://moi.ouraring.com/oauth/v2/ext/oauth-token')
    def test_ambiguous_outcome_is_durable_and_never_reuses_token(self):
        self.fail=True
        with self.assertRaises(HealthError): self.link._access_token(self.connection)
        self.fail=False
        with self.assertRaises(HealthError) as failure: self.link._access_token(self.connection)
        self.assertEqual(failure.exception.code,'OURA_REAUTHORIZE_REQUIRED')
        self.assertEqual(len([c for c in self.calls if c[1] and c[1]['grant_type']=='refresh_token']),1)
    def test_owner_fence_rejects_another_owner(self):
        from dataclasses import replace
        with self.assertRaises(HealthError): self.link._access_token(replace(self.connection,account_id='other'))
    def test_scope_metadata_alone_does_not_prove_resource_denial(self):
        before = len(self.calls)
        self.link._check_consent(self.connection,'heartrate')
        self.assertEqual(len(self.calls),before)
    def test_invalid_rotation_response_burns_refresh_attempt(self):
        self.link.request = lambda *args,**kwargs: {'access_token':'incomplete'}
        with self.assertRaises(HealthError): self.link._access_token(self.connection)
        with self.assertRaises(HealthError) as failure: self.link._access_token(self.connection)
        self.assertEqual(failure.exception.code,'OURA_REAUTHORIZE_REQUIRED')
