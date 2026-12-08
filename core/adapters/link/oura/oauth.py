"""Oura HTTPS protocol; errors never include bodies, codes or credentials."""
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from .... import __version__
from ....language.models import HealthError

SERVERS = {
    'modern': {
        'authorize': 'https://moi.ouraring.com/oauth/v2/ext/oauth-authorize',
        'token': 'https://moi.ouraring.com/oauth/v2/ext/oauth-token',
        'issuer': 'https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous',
        'personal_scope': 'extapi:personal',
    },
    'legacy': {
        'authorize': 'https://cloud.ouraring.com/oauth/authorize',
        'token': 'https://api.ouraring.com/oauth/token',
        'issuer': 'https://cloud.ouraring.com',
        'personal_scope': 'personal',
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
            'Oura rejected the requested permissions. This server requires ' + profile['personal_scope'] +
            '; enable personal information access for this developer application and authorize again'),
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


def request(url, *, form=None, token=None):
    headers = {'User-Agent': 'health-weave/' + __version__, 'Accept': 'application/json'}
    data = None
    if form is not None:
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
        error.close()
        code = {400: 'OAUTH_REJECTED', 401: 'OAUTH_UNAUTHORIZED', 403: 'OAUTH_FORBIDDEN',
                429: 'OAUTH_RATE_LIMITED'}.get(error.code, 'PLATFORM_UNAVAILABLE')
        raise HealthError(code, 'Oura request failed; check application settings, consent or retry later') from None
    except (URLError, OSError, ValueError):
        raise HealthError('PLATFORM_UNAVAILABLE', 'Oura returned no usable response; retry or authorize again') from None
