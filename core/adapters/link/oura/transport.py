"""Bounded exact-byte HTTPS acquisition; credential-bearing redirects are forbidden."""
from dataclasses import dataclass
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from .oauth import NoRedirect
from .... import __version__
from ....language.models import HealthError


@dataclass(frozen=True)
class RawResponse:
    status: int
    headers: dict
    body: bytes


def request_raw(url, *, token, timeout=30, max_bytes=16 * 1024 * 1024, clock=time.monotonic):
    deadline = clock() + timeout
    request = Request(url, headers={'Authorization': 'Bearer ' + token,
        'User-Agent': 'health-weave/' + __version__, 'Accept': 'application/json'})
    try:
        try:
            response = build_opener(NoRedirect()).open(request, timeout=timeout)
        except HTTPError as failure:
            response = failure
        with response:
            # Failed responses are classified by status and safe headers only.
            status = response.code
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
                remaining = deadline - clock()
                if remaining <= 0:
                    raise TimeoutError()
                # Reset the socket timeout to the remaining total budget for every read.
                sock = getattr(getattr(getattr(response, 'fp', None), 'raw', None), '_sock', None)
                if sock is not None:
                    sock.settimeout(remaining)
                chunk = response.read1(min(64 * 1024, max_bytes + 1 - size))
                if clock() > deadline:
                    raise TimeoutError()
                if not chunk:
                    break
                chunks.append(chunk); size += len(chunk)
                if size > max_bytes:
                    raise HealthError('OURA_PAGE_TOO_LARGE', 'Oura page exceeds the bounded byte budget', retryable=True)
            if declared is not None and size != declared:
                raise HealthError('OURA_NETWORK_UNAVAILABLE', 'Oura response ended before its declared length', retryable=True)
            return RawResponse(status, headers, b''.join(chunks))
    except (TimeoutError, socket.timeout):
        raise HealthError('OURA_REQUEST_TIMEOUT', 'Oura request exceeded its total deadline', retryable=True) from None
    except URLError as failure:
        if isinstance(failure.reason, TimeoutError):
            raise HealthError('OURA_REQUEST_TIMEOUT', 'Oura request exceeded its total deadline', retryable=True) from None
        raise HealthError('OURA_NETWORK_UNAVAILABLE', 'Oura request failed before a complete response', retryable=True) from None
    except OSError:
        raise HealthError('OURA_NETWORK_UNAVAILABLE', 'Oura request failed before a complete response', retryable=True) from None
