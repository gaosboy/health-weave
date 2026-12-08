"""Exercise the HTTP boundary using synthetic credentials and responses."""
import base64
import io
import json
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qs
from unittest.mock import patch
from core.adapters.link.oura.oauth import request
from core.language.models import HealthError


class TransportTests(unittest.TestCase):
    def test_basic_client_auth_is_single_header_not_duplicate_body_credentials(self):
        from contextlib import nullcontext
        captured=[]
        class Opener:
            def open(self, req, timeout):
                captured.append(req)
                return nullcontext(io.BytesIO(b'{"accepted":true}'))
        with patch('core.adapters.link.oura.oauth.build_opener',return_value=Opener()):
            result=request('https://moi.ouraring.com/oauth/v2/ext/oauth-token',
                form=dict(grant_type='authorization_code',client_id='synthetic client',client_secret='synthetic:secret',code='synthetic-code'),
                client_auth='client_secret_basic')
        self.assertTrue(result['accepted'])
        req=captured[0]
        decoded=base64.b64decode(req.get_header('Authorization').removeprefix('Basic ')).decode()
        self.assertEqual(decoded,'synthetic+client:synthetic%3Asecret')
        form=parse_qs(req.data.decode())
        self.assertEqual(form['code'],['synthetic-code'])
        self.assertNotIn('client_secret',form)
        self.assertNotIn('client_id',form)

    def test_stage_and_allowlisted_upstream_error_are_reported_without_private_payloads(self):
        cases=[('token','invalid_client',401,'OAUTH_TOKEN_CLIENT_INVALID'),
               ('token','invalid_grant',400,'OAUTH_TOKEN_GRANT_INVALID'),
               ('token',None,401,'OAUTH_TOKEN_UNAUTHORIZED'),
               ('identity',None,401,'OAUTH_IDENTITY_UNAUTHORIZED')]
        for stage,upstream,status,expected in cases:
            with self.subTest(stage=stage,error=upstream):
                body={'error_description':'private raw description','access_token':'private synthetic token'}
                if upstream:body['error']=upstream
                error=HTTPError('https://example.invalid/private?code=private-code',status,'Rejected',{},io.BytesIO(json.dumps(body).encode()))
                class Opener:
                    def open(self,*args,**kwargs):raise error
                url='https://moi.ouraring.com/oauth/v2/ext/oauth-token' if stage=='token' else 'https://api.ouraring.com/v2/usercollection/personal_info'
                with patch('core.adapters.link.oura.oauth.build_opener',return_value=Opener()),self.assertRaises(HealthError) as caught:
                    request(url,form={'client_id':'fake','client_secret':'fake'} if stage=='token' else None)
                self.assertEqual(caught.exception.code,expected)
                for private in ('private raw description','private synthetic token','private-code'):
                    self.assertNotIn(private,str(caught.exception))
