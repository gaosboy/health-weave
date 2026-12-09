"""Oura authorization, serial channel acquisition, and committed-revision mapping."""
import base64
import hashlib
import json
import secrets
import time
import uuid
from urllib.parse import urlencode, urlsplit
from .store import OuraStore
from .collection import Collector, REGISTRY, describe_resources
from .transport import request_raw
from .oauth import IDENTITY, request, server_profile, callback_error
from ....language.models import Connection, HealthError


def validate_redirect(uri):
    try:
        parsed = urlsplit(uri)
        if (parsed.scheme != 'http' or parsed.hostname != 'localhost' or not parsed.port
                or parsed.username or parsed.password or parsed.path != '/oura/callback'
                or parsed.query or parsed.fragment):
            raise ValueError()
        return parsed.port
    except (ValueError, TypeError, AttributeError):
        raise HealthError('INVALID_REDIRECT', 'Use http://localhost:PORT/oura/callback, exactly as registered with Oura') from None


class OuraLink:
    contract_version = '1'
    version = '3'
    mapper_version = '1'
    source = 'oura'
    synthetic = False

    def __init__(self, paths, archive, *, request=request, transport=request_raw,
                 clock=time.monotonic, sleep=time.sleep, wall_clock=time.time,
                 request_timeout=30, page_bytes=16 * 1024 * 1024, page_limit=10000):
        self.paths, self.keys, self.request, self.archive = paths, archive.keys, request, archive
        self.transport, self.clock, self.sleep, self.wall_clock = transport, clock, sleep, wall_clock
        self.request_timeout, self.page_bytes, self.page_limit = request_timeout, page_bytes, page_limit
        self._channel = None

    def describe(self):
        from ....language.health.entities import ENTITY_TYPES
        return {'source': self.source, 'version': self.version, 'synthetic': False, 'oauth': True,
                'entities': sorted(ENTITY_TYPES), 'mapper_version': self.mapper_version, 'channel_schema': 'oura-1.43', 'range': True, 'incremental': True, 'webhook': False,
                'channel_model': True, 'resources': describe_resources(), 'api_version': '2.0', 'snapshot': '1.43'}

    def channel_store(self):
        if self._channel is None:
            from .channel_store import OuraChannelStore
            self._channel = OuraChannelStore(self.paths, self.archive)
        return self._channel

    def collect(self, connection, resource, start, end, kind, timezone, operation_id, commit_guard):
        self._check_consent(connection, resource)
        yield from Collector(self).collect(connection, resource, start, end, kind, timezone, operation_id, commit_guard)

    def map_revision(self, revision):
        from .mapper import map_revision
        return map_revision(revision)

    def _check_consent(self, connection, resource):
        if resource not in REGISTRY:
            raise HealthError('OURA_ITEMS_INVALID', 'Select a supported Oura resource')
        with self._store().connect() as db:
            row = db.execute('SELECT granted_scopes FROM bindings WHERE account_id=? AND connection_id=? AND oura_user_id=?',
                (connection.account_id, connection.connection_id, connection.adapter_account_ref)).fetchone()
        if row and row['granted_scopes'] is not None:
            granted = {scope.removeprefix('extapi:') for scope in row['granted_scopes'].split()}
            if not set(REGISTRY[resource].scopes).issubset(granted):
                raise HealthError('OURA_SCOPE_REQUIRED', 'Selected Oura resource needs additional consent; run health-weave oura bind and choose access on the Oura consent page')

    def _access_token(self, connection, *, force_refresh=False, rejected_token=None):
        store = self._store()
        attempt = str(uuid.uuid4())
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM bindings WHERE account_id=? AND connection_id=? AND oura_user_id=?',
                (connection.account_id, connection.connection_id, connection.adapter_account_ref)).fetchone()
            if row is None or row['status'] != 'active':
                raise HealthError('AUTHORIZATION_UNAVAILABLE', 'An active Oura binding is required for this owner and connection')
            tokens = store.decrypt(row['tokens'])
            if tokens.get('_refresh_attempt'):
                raise HealthError('OURA_REAUTHORIZE_REQUIRED', 'Previous single-use refresh outcome is uncertain; authorize again')
            if ((not force_refresh or (rejected_token is not None and rejected_token != tokens['access_token']))
                    and row['expires_at'] > self.wall_clock() + 30):
                return tokens['access_token']
            app = db.execute('SELECT * FROM applications WHERE client_id=?', (row['client_id'],)).fetchone()
            tokens['_refresh_attempt'] = attempt
            # Commit the consumption marker before contacting the one-use token endpoint.
            db.execute('UPDATE bindings SET tokens=? WHERE connection_id=?', (store.encrypt(tokens), connection.connection_id))
        profile = server_profile(row['authorization_server'])
        replacement = self.request(profile['token'], form=dict(grant_type='refresh_token',
            refresh_token=tokens['refresh_token'], client_id=row['client_id'], client_secret=store.decrypt(app['secret'])))
        self._validate_tokens(replacement)
        replacement = {key: replacement[key] for key in ('access_token', 'refresh_token', 'token_type', 'expires_in', 'scope') if key in replacement}
        replacement['received_at'] = self.wall_clock()
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            current = db.execute('SELECT * FROM bindings WHERE account_id=? AND connection_id=? AND oura_user_id=?',
                (connection.account_id, connection.connection_id, connection.adapter_account_ref)).fetchone()
            if (current is None or current['status'] != 'active' or current['client_id'] != row['client_id']
                    or current['authorization_server'] != row['authorization_server']
                    or store.decrypt(current['tokens']).get('_refresh_attempt') != attempt):
                raise HealthError('OURA_REAUTHORIZE_REQUIRED', 'Oura binding changed during refresh; authorize again')
            scopes = replacement.get('scope', current['granted_scopes'])
            db.execute('UPDATE bindings SET tokens=?,expires_at=?,granted_scopes=? WHERE connection_id=?',
                (store.encrypt(replacement), replacement['received_at'] + replacement['expires_in'], scopes, connection.connection_id))
        return replacement['access_token']

    def _store(self):
        return OuraStore(self.paths, self.keys)

    def bind(self, connection):
        raise HealthError('AUTHORIZATION_REQUIRED', 'Use health-weave oura bind in an interactive terminal')

    def fetch(self, connection, window):
        raise HealthError('SYNC_UNSUPPORTED', 'Oura binding is available; health synchronization is not implemented')

    def normalize(self, connection, batch):
        raise HealthError('SYNC_UNSUPPORTED', 'Oura health mapping is not implemented')

    def prepare(self, actor, owner, *, client_id, redirect_uri, client_secret=None, authorization_server='modern'):
        validate_redirect(redirect_uri)
        profile = server_profile(authorization_server)
        if not isinstance(client_id, str) or not client_id.strip():
            raise HealthError('INVALID_APPLICATION', 'Client ID is required')
        client_id = client_id.strip()
        store = self._store()
        state, verifier, session_id = secrets.token_urlsafe(32), secrets.token_urlsafe(64), str(uuid.uuid4())
        created = time.time()
        with store.connect() as db:
            # A typo can be corrected only before any saved grant uses the app.
            existing = db.execute('SELECT secret FROM applications WHERE client_id=?', (client_id,)).fetchone()
            if client_secret is None and existing:
                client_secret = store.decrypt(existing['secret'])
            if not isinstance(client_secret, str) or not client_secret.strip():
                raise HealthError('INVALID_APPLICATION', 'Client Secret is required for a new application')
            if existing and store.decrypt(existing['secret']) != client_secret:
                used = db.execute('SELECT 1 FROM bindings WHERE client_id=?', (client_id,)).fetchone()
                staged = db.execute("SELECT 1 FROM sessions WHERE client_id=? AND status IN ('tokens_received','bound')", (client_id,)).fetchone()
                if used or staged:
                    raise HealthError('APPLICATION_SECRET_MISMATCH', 'This application has saved grants; shared secret rotation is not supported')
                db.execute("UPDATE sessions SET status='cancelled',verifier=NULL WHERE client_id=? AND status IN ('waiting','exchanging')", (client_id,))
            db.execute('INSERT INTO applications(client_id,secret,redirect_uri,updated_at,authorization_server) VALUES(?,?,?,?,?) ON CONFLICT(client_id) DO UPDATE SET secret=excluded.secret,redirect_uri=excluded.redirect_uri,updated_at=excluded.updated_at,authorization_server=excluded.authorization_server',
                       (client_id, store.encrypt(client_secret), redirect_uri, created, authorization_server))
            db.execute("UPDATE sessions SET status='expired',verifier=NULL WHERE status='waiting' AND expires_at<?", (created,))
            db.execute('INSERT INTO sessions(session_id,actor_account_id,account_id,client_id,redirect_uri,state_hash,verifier,tokens,created_at,expires_at,status,connection_id,authorization_server,requested_scopes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (session_id, actor, owner, client_id, redirect_uri, hashlib.sha256(state.encode()).hexdigest(),
                        store.encrypt(verifier), None, created, created + 600, 'waiting', None, authorization_server, ''))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        url = profile['authorize'] + '?' + urlencode(dict(response_type='code', client_id=client_id,
            redirect_uri=redirect_uri, state=state, code_challenge=challenge, code_challenge_method='S256'))
        return {'session_id': session_id, 'authorization_url': url, 'redirect_uri': redirect_uri, 'expires_in': 600, 'account_id': owner, 'actor_account_id': actor, 'authorization_server': authorization_server, 'expected_issuer': profile['issuer']}

    def _session(self, db, actor, owner, session_id):
        row = db.execute('SELECT * FROM sessions WHERE session_id=? AND actor_account_id=? AND account_id=?',
                         (session_id, actor, owner)).fetchone()
        if not row:
            raise HealthError('AUTHORIZATION_UNAVAILABLE', 'Authorization session is unavailable for this caller and owner')
        return row

    def complete(self, actor, owner, session_id, *, state, code=None, error=None, issuer=None):
        store = self._store()
        with store.connect() as db:
            row = self._session(db, actor, owner, session_id)
            if not isinstance(state, str) or not secrets.compare_digest(row['state_hash'], hashlib.sha256(state.encode()).hexdigest()):
                raise HealthError('OAUTH_STATE_INVALID', 'Callback state does not match this authorization')
            profile = server_profile(row['authorization_server'])
            if issuer is not None and issuer != profile['issuer']:
                raise HealthError('OAUTH_ISSUER_INVALID', 'Callback issuer does not match the selected Oura authorization server')
            if row['status'] != 'waiting' or row['expires_at'] < time.time():
                raise HealthError('AUTHORIZATION_EXPIRED', 'Start a new authorization or use oura recover for saved tokens')
            if error:
                db.execute("UPDATE sessions SET status=?,verifier=NULL WHERE session_id=?",
                           ('denied' if error == 'access_denied' else 'failed', session_id))
            elif not isinstance(code, str) or not code:
                raise HealthError('OAUTH_CODE_MISSING', 'Callback did not include an authorization code')
            else:
                # Mark before network I/O: an interrupted exchange must never reuse the code.
                db.execute("UPDATE sessions SET status='exchanging' WHERE session_id=?", (session_id,))
            app = db.execute('SELECT * FROM applications WHERE client_id=?', (row['client_id'],)).fetchone()
        if error:
            raise callback_error(error, profile)
        tokens = self.request(profile['token'], form=dict(grant_type='authorization_code', code=code,
            client_id=row['client_id'], client_secret=store.decrypt(app['secret']),
            redirect_uri=row['redirect_uri'], code_verifier=store.decrypt(row['verifier'])))
        self._validate_tokens(tokens)
        tokens = {k: tokens[k] for k in ('access_token', 'refresh_token', 'token_type', 'expires_in', 'scope') if k in tokens}
        tokens['received_at'] = time.time()
        with store.connect() as db:
            db.execute("UPDATE sessions SET tokens=?,status='tokens_received',verifier=NULL WHERE session_id=?",
                       (store.encrypt(tokens), session_id))
        return self._finish(store, actor, owner, session_id)

    def _validate_tokens(self, tokens):
        if (not isinstance(tokens, dict) or any(not isinstance(tokens.get(k), str) or not tokens[k] for k in ('access_token', 'refresh_token'))
                or not isinstance(tokens.get('token_type'), str) or tokens['token_type'].lower() != 'bearer'
                or type(tokens.get('expires_in')) is not int or tokens['expires_in'] <= 0
                or ('scope' in tokens and not isinstance(tokens['scope'], str))):
            raise HealthError('OAUTH_RESPONSE_INVALID', 'Oura token response is incomplete; authorize again')

    def _finish(self, store, actor, owner, session_id):
        with store.connect() as db:
            row = self._session(db, actor, owner, session_id)
            if row['status'] in ('completed', 'superseded'):
                return None
            if row['status'] == 'bound':
                binding = db.execute('SELECT * FROM bindings WHERE connection_id=?', (row['connection_id'],)).fetchone()
                return Connection(binding['connection_id'], owner, 'oura', binding['oura_user_id'])
            if row['status'] != 'tokens_received':
                raise HealthError('AUTHORIZATION_UNAVAILABLE', 'No saved grant is available; authorize again')
            tokens = store.decrypt(row['tokens'])
            current = db.execute('SELECT authorized_at FROM bindings WHERE account_id=?', (owner,)).fetchone()
            if current and current['authorized_at'] >= tokens['received_at']:
                db.execute("UPDATE sessions SET status='superseded',tokens=NULL WHERE session_id=?", (session_id,))
                return None
        if tokens['received_at'] + tokens['expires_in'] <= time.time():
            raise HealthError('AUTHORIZATION_EXPIRED', 'Saved access token expired; authorize again')
        if 'scope' in tokens and not {'personal', 'extapi:personal'}.intersection(tokens['scope'].split()):
            raise HealthError('OAUTH_SCOPE_REQUIRED', 'Grant personal permission to identify the Oura user; authorize again')
        info = self.request(IDENTITY, token=tokens['access_token'])
        user = info.get('id')
        if not isinstance(user, str) or not user or len(user) > 256:
            raise HealthError('OAUTH_IDENTITY_INVALID', 'Oura did not return a stable user ID; check personal consent')
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT * FROM bindings WHERE account_id=? OR oura_user_id=?', (owner, user)).fetchall()
            if any(r['account_id'] != owner or r['oura_user_id'] != user for r in old):
                db.execute("UPDATE sessions SET status='conflict',tokens=NULL WHERE session_id=?", (session_id,))
                conflict = True
            else:
                conflict = False
                connection_id = old[0]['connection_id'] if old else str(uuid.uuid4())
                scopes = tokens.get('scope')
                db.execute('INSERT INTO bindings(account_id,oura_user_id,connection_id,client_id,tokens,requested_scopes,granted_scopes,expires_at,authorized_at,status,authorization_server) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(account_id) DO UPDATE SET client_id=excluded.client_id,tokens=excluded.tokens,requested_scopes=excluded.requested_scopes,granted_scopes=excluded.granted_scopes,expires_at=excluded.expires_at,authorized_at=excluded.authorized_at,status=excluded.status,authorization_server=excluded.authorization_server',
                    (owner, user, connection_id, row['client_id'], store.encrypt(tokens), row['requested_scopes'], scopes,
                     tokens['received_at'] + tokens['expires_in'], tokens['received_at'], 'pending', row['authorization_server']))
                db.execute("UPDATE sessions SET status='bound',connection_id=?,tokens=NULL WHERE session_id=?", (connection_id, session_id))
        if conflict:
            raise HealthError('ACCOUNT_ALREADY_BOUND', 'This Account or Oura user already has a different binding; ownership was not changed')
        return Connection(connection_id, owner, 'oura', user)

    def confirm(self, connection):
        with self._store().connect() as db:
            db.execute("UPDATE bindings SET status='active' WHERE account_id=? AND connection_id=? AND oura_user_id=?",
                       (connection.account_id, connection.connection_id, connection.adapter_account_ref))
            db.execute("UPDATE sessions SET status='completed' WHERE connection_id=? AND status='bound'", (connection.connection_id,))

    def recover(self, actor, owner):
        store = self._store()
        with store.connect() as db:
            rows = db.execute("SELECT session_id FROM sessions WHERE actor_account_id=? AND account_id=? AND status IN ('tokens_received','bound') ORDER BY created_at", (actor, owner)).fetchall()
        for row in rows:
            try:
                connection = self._finish(store, actor, owner, row['session_id'])
                if connection is not None:
                    yield {'connection': connection}
            except HealthError as error:
                if error.code in ('AUTHORIZATION_EXPIRED', 'OAUTH_SCOPE_REQUIRED', 'OAUTH_UNAUTHORIZED', 'OAUTH_IDENTITY_UNAUTHORIZED', 'OAUTH_IDENTITY_INVALID'):
                    with store.connect() as db:
                        db.execute("UPDATE sessions SET status='failed',tokens=NULL,verifier=NULL WHERE session_id=? AND status='tokens_received'", (row['session_id'],))
                yield {'error': error.to_dict()}

    def cancel(self, actor, owner, session_id):
        with self._store().connect() as db:
            self._session(db, actor, owner, session_id)
            db.execute("UPDATE sessions SET status='cancelled',verifier=NULL WHERE session_id=? AND status='waiting'", (session_id,))

    def status(self, owner):
        if not (self.paths.data / 'providers/oura/auth.sqlite3').exists():
            return []
        with self._store().connect() as db:
            return [{**dict(row), 'scope_request_mode': 'user_choice' if not row['requested_scopes'] else 'explicit'}
                    for row in db.execute('SELECT account_id,oura_user_id,connection_id,client_id,requested_scopes,granted_scopes,expires_at,authorized_at,status,authorization_server FROM bindings WHERE account_id=?', (owner,))]

    def applications(self):
        if not (self.paths.data / 'providers/oura/auth.sqlite3').exists():
            return []
        with self._store().connect() as db:
            return [dict(r) for r in db.execute('SELECT client_id,redirect_uri,authorization_server FROM applications ORDER BY updated_at DESC')]

    def diagnose_application(self, client_id):
        """Two explicit authentication probes; never use a real grant or save tokens."""
        store = self._store()
        with store.connect() as db:
            app = db.execute('SELECT * FROM applications WHERE client_id=?', (client_id,)).fetchone()
            if not app:
                raise HealthError('INVALID_APPLICATION', 'Select a locally configured Oura application')
        profile = server_profile(app['authorization_server'])
        secret = store.decrypt(app['secret'])
        results = []
        for method in ('client_secret_post', 'client_secret_basic'):
            try:
                self.request(profile['token'], form=dict(grant_type='authorization_code',
                    code='health-weave-diagnostic-' + secrets.token_urlsafe(32),
                    client_id=client_id, client_secret=secret, redirect_uri=app['redirect_uri'],
                    code_verifier=secrets.token_urlsafe(64)), client_auth=method)
            except HealthError as error:
                results.append({'method': method, 'http_status': getattr(error, 'http_status', None), 'error_code': error.code})
            else:
                results.append({'method': method, 'http_status': 200, 'error_code': 'UNEXPECTED_SUCCESS'})
        return {'authorization_server': app['authorization_server'], 'results': results}

    def application_secret_matches(self, client_id, client_secret):
        """Explicit local comparison; never returns the stored credential."""
        if not isinstance(client_secret, str):
            raise HealthError('INVALID_APPLICATION', 'A candidate Client Secret is required')
        store = self._store()
        with store.connect() as db:
            row = db.execute('SELECT secret FROM applications WHERE client_id=?', (client_id,)).fetchone()
            if not row:
                raise HealthError('INVALID_APPLICATION', 'Select a locally configured Oura application')
            return secrets.compare_digest(store.decrypt(row['secret']).encode(), client_secret.encode())
