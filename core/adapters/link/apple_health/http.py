"""Local HTTP receiver. Never log request lines, bodies, headers or tracebacks."""
from hashlib import md5
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Network
import os
import re
import secrets
from threading import Lock

from ....language.models import HealthError
from .protocol import KINDS, LIMITS, Rejection, canonical, decode, uuid


# Multiple simultaneous listeners in one process can serve the same local
# actor. A token always selects its issuing session, including its owner.
_sessions = {}
_session_lock = Lock()


class Server(ThreadingHTTPServer):
    daemon_threads = False

    def handle_error(self, request, client_address):
        pass


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        pass

    def body(self, signed=False):
        lengths = self.headers.get_all('Content-Length', [])
        if ('Transfer-Encoding' in self.headers or len(lengths) != 1
                or not re.fullmatch('[0-9]{1,18}', lengths[0])):
            raise Rejection(400, 'INVALID_REQUEST')
        size = int(lengths[0])
        if size > LIMITS['max_body_bytes']:
            # Bounded discard lets a sender finish a near-limit write and read the error.
            remaining = min(size, 2 * LIMITS['max_body_bytes'])
            self.connection.settimeout(1)
            try:
                while remaining:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
            except TimeoutError:
                pass
            raise Rejection(413, 'BODY_TOO_LARGE')
        if ('Content-Encoding' in self.headers or len(self.headers.get_all('Content-Type', [])) != 1
                or self.headers.get_content_type() != 'application/json'
                or self.headers.get_content_charset('utf-8') != 'utf-8'):
            raise Rejection(415, 'UNSUPPORTED_CONTENT')
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise Rejection(400, 'INVALID_REQUEST')
        if signed:
            hashes = self.headers.get_all('X-Body-MD5', [])
            if not hashes:
                raise Rejection(400, 'BODY_MD5_MISSING')
            if len(hashes) != 1 or not re.fullmatch('[0-9a-f]{32}', hashes[0]):
                raise Rejection(400, 'BODY_MD5_INVALID')
            if md5(raw, usedforsecurity=False).hexdigest() != hashes[0]:
                raise Rejection(400, 'BODY_MD5_MISMATCH')
        return raw

    def route(self):
        server = self.server
        auth = self.headers.get_all('Authorization', [])
        with _session_lock:
            server = _sessions.get((server.scope, auth[0].encode())) if len(auth) == 1 else None
        if server is None:
            raise Rejection(401, 'PAIRING_REQUIRED')
        prefix = '/v1/apple-health/'
        if not self.path.startswith(prefix):
            raise Rejection(404, 'NOT_FOUND')
        path = self.path[len(prefix):]
        if self.command == 'GET' or path.endswith('/abandon'):
            if 'Transfer-Encoding' in self.headers or self.headers.get_all('Content-Length', []) not in ([], ['0']):
                raise Rejection(400, 'INVALID_REQUEST')
        receiver = server.receiver
        if self.command == 'GET' and path == 'accounts':
            conn = server.bound
            return 200, dict(accounts=receiver.accounts(), bound_account_id=conn.account_id if conn else None)
        if self.command == 'GET' and path == 'capabilities':
            receiver.accounts()
            return 200, dict(api_version=1, page_schema_versions=[1], body_checksum='md5', resource_kinds=KINDS,
                             integrated_type_identifiers=receiver.identifiers, limits=LIMITS)
        if self.command == 'POST' and path == 'account-bindings':
            req = decode(self.body())
            if not isinstance(req, dict) or not all(isinstance(req.get(k), str) and 0 < len(req[k].strip()) <= 512
                                                    for k in ('account_id', 'apple_user_id')):
                raise Rejection(400, 'INVALID_REQUEST')
            with server.binding_lock:
                owner = req['account_id']
                if server.bound and server.bound.account_id != owner:
                    raise Rejection(409, 'BINDING_CONFLICT')
                conn, created = receiver.pair(owner, server.namespace, req['apple_user_id'])
                server.bound = conn
            return 201 if created else 200, dict(account_id=owner, connection_id=conn.connection_id, status='bound')
        route = re.fullmatch(r'accounts/([^/]+)/streams/([^/]+)(/abandon|/pages/([0-9]{1,18}))?', path)
        if route:
            owner, stream, suffix, ordinal = route.groups()
            conn = server.bound
            if not conn or owner != conn.account_id:
                raise Rejection(403, 'ACCOUNT_SCOPE')
            try:
                stream = uuid(stream)
            except ValueError:
                raise Rejection(400, 'INVALID_REQUEST') from None
            if self.command == 'PUT' and ordinal is not None:
                receiver.authorize(conn)
                return receiver.receive(conn, stream, int(ordinal), self.body(True))
            if self.command == 'GET' and not suffix or self.command == 'POST' and suffix == '/abandon':
                return receiver.receive(conn, stream, abandon=bool(suffix))
        raise Rejection(404, 'NOT_FOUND')

    def respond(self, status, payload):
        raw = canonical(payload)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def fail(self, status, code):
        self.respond(status, dict(ok=False, error=dict(code=code, message=code.replace('_', ' ').capitalize()+'.',
                                                       retryable=status == 503 or code == 'LEASE_BUSY')))

    def send_error(self, code, *args, **kwargs):
        self.fail(400, 'INVALID_REQUEST')

    def dispatch(self):
        try:
            status, data = self.route()
        except Rejection as exc:
            return self.fail(exc.status, exc.code)
        except HealthError as exc:
            if exc.code in ('ACCOUNT_SCOPE', 'ACCOUNT_UNAVAILABLE', 'CALLER_INVALID', 'CONNECTION_UNAVAILABLE'):
                return self.fail(403, 'ACCOUNT_SCOPE')
            if exc.code == 'SYNC_RUNNING':
                return self.fail(409, 'LEASE_BUSY')
            return self.fail(503, 'KEY_UNAVAILABLE' if exc.code == 'KEY_UNAVAILABLE' else 'STORAGE_UNAVAILABLE')
        except Exception:
            return self.fail(503, 'STORAGE_UNAVAILABLE')
        self.respond(status, dict(ok=True, data=data))

    do_GET = do_POST = do_PUT = dispatch


def serve(receiver, *, host, port, namespace, token_file):
    address = IPv4Address(host)
    if not (address.is_loopback or any(address in IPv4Network(net) for net in
                                      ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))):
        raise HealthError('INVALID_HOST', 'Choose loopback or a trusted private IPv4 address')
    with Server((host, port), Handler) as server:
        token = secrets.token_urlsafe(32)
        server.receiver, server.namespace, server.bound = receiver, namespace, None
        server.binding_lock = Lock()
        server.scope = (receiver.engine.paths.root, receiver.context.actor_account_id, namespace, host)
        session = (server.scope, ('Bearer ' + token).encode())
        fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, 'w') as output:
                output.write(token)
            print(f'Apple Health listening on {host}:{server.server_port}', flush=True)
            with _session_lock:
                _sessions[session] = server
            server.serve_forever()
        finally:
            with _session_lock:
                _sessions.pop(session, None)
            token_file.unlink(missing_ok=True)
