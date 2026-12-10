"""Oura HTTPS protocol; errors never include bodies, codes or credentials."""
import base64
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote_plus
from urllib.request import Request, build_opener, HTTPRedirectHandler
from .... import __version__
from ....language.models import HealthError

OURA_ISSUER = 'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous'

SERVERS = {
    'modern': {
        'authorize': 'https://moi.ouraring.com/oauth/v2/ext/oauth-authorize',
        'token': 'https://moi.ouraring.com/oauth/v2/ext/oauth-token',
        'issuer': OURA_ISSUER,
        'callback_issuers': (OURA_ISSUER,),
    },
    'legacy': {
        'authorize': 'https://cloud.ouraring.com/oauth/authorize',
        'token': 'https://api.ouraring.com/oauth/token',
        # Cloud is also an entry gateway to Oura's modern authorization server.
        # Keep its documented API token pair; never route tokens from callback input.
        'issuer': OURA_ISSUER,
        'callback_issuers': (OURA_ISSUER, 'https://cloud.ouraring.com'),
    },
}


def server_profile(name):
    if name not in SERVERS:
        raise HealthError('OAUTH_SERVER_INVALID', 'Select modern or legacy Oura authorization server')
    return SERVERS[name]


def callback_error(error, profile):
    # Static allowlisted messages: never echo upstream error_description/URLs.
    messages = {
        'access_denied': ('OAUTH_DENIED', 'Oura authorization was denied; no binding created'),
        'invalid_scope': ('OAUTH_SCOPE_INVALID',
            'Oura rejected authorization permissions; check the application settings and selected server, then retry binding and choose permissions on the Oura consent page'),
        'invalid_request': ('OAUTH_REQUEST_INVALID', 'Oura rejected the authorization request; check Client ID, registered callback and selected server'),
        'invalid_client': ('OAUTH_CLIENT_INVALID', 'Oura did not accept this application; verify its Client ID and server'),
        'unauthorized_client': ('OAUTH_CLIENT_INVALID', 'This application is not permitted to use the selected authorization flow'),
    }
    code, message = messages.get(error, ('OAUTH_CALLBACK_FAILED', 'Oura authorization failed before token exchange; check application permissions and authorize again'))
    return HealthError(code, message)

IDENTITY = 'https://api.ouraring.com/v2/usercollection/personal_info'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, *, form=None, token=None, client_auth='client_secret_post'):
    headers = {'User-Agent': 'health-weave/' + __version__, 'Accept': 'application/json'}
    data = None
    if form is not None:
        form = dict(form)
        if client_auth == 'client_secret_basic':
            client_id, secret = form.pop('client_id'), form.pop('client_secret')
            pair = quote_plus(client_id) + ':' + quote_plus(secret)
            headers['Authorization'] = 'Basic ' + base64.b64encode(pair.encode()).decode()
        elif client_auth != 'client_secret_post':
            raise HealthError('OAUTH_CLIENT_AUTH_INVALID', 'Select client_secret_post or client_secret_basic')
        data = urlencode(form).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        with build_opener(NoRedirect()).open(Request(url, data=data, headers=headers), timeout=20) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError()
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError()
            return result
    except HTTPError as error:
        status = error.code
        upstream = None
        try:
            with error:
                body = error.read(16384)
            parsed = json.loads(body)
            if isinstance(parsed, dict) and parsed.get('error') in ('invalid_client', 'invalid_grant', 'invalid_scope', 'invalid_request'):
                upstream = parsed['error']
        except (ValueError, OSError):
            error.close()
        stage = 'token' if form is not None else ('identity' if url == IDENTITY else 'platform')
        if stage == 'token' and upstream == 'invalid_client':
            code, message = 'OAUTH_TOKEN_CLIENT_INVALID', 'Oura rejected the application during token exchange; verify Client Secret and the registered client authentication method'
        elif stage == 'token' and upstream == 'invalid_grant':
            code, message = 'OAUTH_TOKEN_GRANT_INVALID', 'Oura rejected the authorization code or PKCE during token exchange; start a fresh binding'
        elif status == 401 and stage in ('token', 'identity'):
            code = 'OAUTH_' + stage.upper() + '_UNAUTHORIZED'
            message = ('Oura rejected client authentication during token exchange; verify Client Secret and client authentication method' if stage == 'token'
                       else 'Oura rejected the saved access token during identity lookup; authorize again')
        else:
            code = {400: 'OAUTH_REJECTED', 401: 'OAUTH_UNAUTHORIZED', 403: 'OAUTH_FORBIDDEN',
                    429: 'OAUTH_RATE_LIMITED'}.get(status, 'PLATFORM_UNAVAILABLE')
            message = 'Oura ' + stage + ' request failed; check application settings, consent or retry later'
        failure = HealthError(code, message)
        failure.http_status = status
        raise failure from None
    except (URLError, OSError, ValueError):
        raise HealthError('PLATFORM_UNAVAILABLE', 'Oura returned no usable response; retry or authorize again') from None
