"""Exact-byte HTTPS with one deadline across DNS, connect, TLS, headers and body.

Python's system resolver has no cancellable timeout. A credential-free resolver
child is killed and reaped on expiry; all HTTP work remains synchronous in this
process. Every socket receive, including header parsing, uses the time remaining.
"""
from dataclasses import dataclass
import http.client
import io
import json
import socket
import ssl
import subprocess
import sys
import time
from urllib.parse import urlsplit
from .... import __version__
from ....language.models import HealthError


@dataclass(frozen=True)
class RawResponse:
    status: int
    headers: dict
    body: bytes


def _remaining(deadline, clock):
    remaining = deadline - clock()
    if remaining <= 0:
        raise TimeoutError()
    return remaining


# Output is explicitly capped, contains only public network addresses, and does
# not include credentials, request paths, cursors, or platform response content.
_RESOLVE = '''import json,socket,sys
rows=socket.getaddrinfo(sys.argv[1],int(sys.argv[2]),type=socket.SOCK_STREAM)
result=json.dumps([[int(f),int(t),int(p),'',a] for f,t,p,c,a in rows[:64]])
if len(result)>65536: sys.exit(2)
sys.stdout.write(result)
'''


def _resolve_addresses(host, port, deadline, clock):
    # subprocess.run kills and waits for its child before propagating timeout;
    # its context manager also closes both pipes on every exit path.
    try:
        result = subprocess.run([sys.executable, '-I', '-c', _RESOLVE, host, str(port)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=_remaining(deadline, clock), check=True)
    except subprocess.TimeoutExpired:
        raise TimeoutError() from None
    _remaining(deadline, clock)
    if len(result.stdout) > 65536:
        raise OSError('Unusable resolver output')
    rows = json.loads(result.stdout)
    if not isinstance(rows, list) or not rows or len(rows) > 64:
        raise OSError('Unusable resolver output')
    addresses = []
    for family, kind, protocol, canonical, address in rows:
        if family not in (socket.AF_INET, socket.AF_INET6) or kind != socket.SOCK_STREAM:
            raise OSError('Unusable resolver output')
        addresses.append((family, kind, protocol, canonical, tuple(address)))
    return addresses


class _DeadlineReader(io.RawIOBase):
    def __init__(self, sock, deadline, clock):
        self.sock, self.deadline, self.clock = sock, deadline, clock
        # SocketIO retains ownership when HTTPConnection closes a nonpersistent
        # socket before its response body has been drained.
        self.stream = sock.makefile('rb', buffering=0)
    def close(self):
        try:
            self.stream.close()
        finally:
            super().close()
    def readable(self):
        return True
    def readinto(self, buffer):
        self.sock.settimeout(_remaining(self.deadline, self.clock))
        count = self.stream.readinto(buffer)
        _remaining(self.deadline, self.clock)
        return count


class _DeadlineSocket:
    def __init__(self, sock, deadline, clock):
        self.sock, self.deadline, self.clock = sock, deadline, clock
    def __getattr__(self, name):
        return getattr(self.sock, name)
    def makefile(self, mode, buffering=None):
        if mode != 'rb':
            raise ValueError('Only bounded binary reads are supported')
        return io.BufferedReader(_DeadlineReader(self.sock, self.deadline, self.clock))
    def sendall(self, data):
        self.sock.settimeout(_remaining(self.deadline, self.clock))
        self.sock.sendall(data)
        _remaining(self.deadline, self.clock)


class _DeadlineHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, *, deadline, clock):
        self.deadline, self.clock = deadline, clock
        super().__init__(host, timeout=_remaining(deadline, clock), context=ssl.create_default_context())
    def connect(self):
        addresses = _resolve_addresses(self.host, self.port, self.deadline, self.clock)
        failure = None
        for family, kind, protocol, _, address in addresses:
            raw = socket.socket(family, kind, protocol)
            secure = None
            try:
                raw.settimeout(_remaining(self.deadline, self.clock))
                raw.connect(address)
                raw.settimeout(_remaining(self.deadline, self.clock))
                secure = self._context.wrap_socket(raw, server_hostname=self.host)
                _remaining(self.deadline, self.clock)
                self.sock = _DeadlineSocket(secure, self.deadline, self.clock)
                return
            except BaseException as exc:
                if secure is not None:
                    secure.close()
                raw.close()
                if not isinstance(exc, OSError) or isinstance(exc, TimeoutError):
                    raise
                failure = exc
        raise failure or OSError('No usable address')


def request_raw(url, *, token, timeout=30, max_bytes=16 * 1024 * 1024, clock=time.monotonic):
    deadline = clock() + timeout
    connection = None
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or parsed.hostname != 'api.ouraring.com'
                or parsed.port not in (None, 443) or parsed.username or parsed.password
                or parsed.fragment or not parsed.path.startswith('/v2/usercollection/')):
            raise HealthError('OURA_ENDPOINT_INVALID', 'Use a registered Oura HTTPS resource endpoint')
        connection = _DeadlineHTTPSConnection(parsed.hostname, deadline=deadline, clock=clock)
        path = parsed.path + ('?' + parsed.query if parsed.query else '')
        connection.request('GET', path, headers={'Authorization': 'Bearer ' + token,
            'User-Agent': 'health-weave/' + __version__, 'Accept': 'application/json'})
        with connection.getresponse() as response:
            _remaining(deadline, clock)
            # Redirects are returned, never followed. Failed response bodies are
            # neither decoded nor reflected in safe error results.
            status = response.status
            headers = {key: value for key, value in response.headers.items()
                       if key.lower() in ('retry-after', 'x-ratelimit-reset')}
            if status != 200:
                return RawResponse(status, headers, b'')
            declared = response.headers.get('Content-Length')
            try:
                declared = int(declared) if declared is not None else None
                if declared is not None and declared < 0:
                    raise ValueError()
            except (ValueError, TypeError):
                raise HealthError('OURA_NETWORK_UNAVAILABLE', 'Oura response has an invalid length', retryable=True) from None
            if declared is not None and declared > max_bytes:
                raise HealthError('OURA_PAGE_TOO_LARGE', 'Oura page exceeds the bounded byte budget', retryable=True)
            chunks, size = [], 0
            while True:
                _remaining(deadline, clock)
                chunk = response.read1(min(64 * 1024, max_bytes + 1 - size))
                _remaining(deadline, clock)
                if not chunk:
                    break
                chunks.append(chunk); size += len(chunk)
                if size > max_bytes:
                    raise HealthError('OURA_PAGE_TOO_LARGE', 'Oura page exceeds the bounded byte budget', retryable=True)
            if declared is not None and size != declared:
                raise HealthError('OURA_NETWORK_UNAVAILABLE', 'Oura response ended before its declared length', retryable=True)
            return RawResponse(status, headers, b''.join(chunks))
    except TimeoutError:
        raise HealthError('OURA_REQUEST_TIMEOUT', 'Oura request exceeded its total deadline', retryable=True) from None
    except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError):
        raise HealthError('OURA_NETWORK_UNAVAILABLE', 'Oura request failed before a complete response', retryable=True) from None
    finally:
        if connection is not None:
            connection.close()
