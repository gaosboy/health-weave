"""Local synthetic protocol checks; never connect to the Oura service."""
from contextlib import contextmanager
import socket
import ssl
import threading
import time
import unittest
from unittest.mock import patch
from core.adapters.link.oura.transport import request_raw
from core.language.models import HealthError


@contextmanager
def local_response(parts, pause=0):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0)); listener.listen(1); listener.settimeout(1)
    address = listener.getsockname()
    stopped = threading.Event()
    calls = []
    def serve():
        try:
            client, _ = listener.accept()
            with client:
                client.settimeout(1)
                request = bytearray()
                while b'\r\n\r\n' not in request:
                    part = client.recv(4096)
                    if not part:
                        return
                    request.extend(part)
                calls.append(bytes(request))
                for part in parts:
                    if stopped.wait(pause): break
                    client.sendall(part)
        except OSError:
            pass
    thread = threading.Thread(target=serve)
    thread.start()
    resolved = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', address)]
    try:
        with patch('core.adapters.link.oura.transport._resolve_addresses', return_value=resolved, create=True), \
             patch('socket.getaddrinfo', return_value=resolved), \
             patch('urllib.request.getproxies', return_value={}), \
             patch.object(ssl.SSLContext, 'wrap_socket', lambda self, sock, **kwargs: sock):
            yield calls
    finally:
        stopped.set(); listener.close(); thread.join(timeout=2)
        if thread.is_alive():
            raise AssertionError('Synthetic listener was not joined')


class RawTransportTests(unittest.TestCase):
    url = 'https://api.ouraring.com/v2/usercollection/sleep'
    def test_trickling_headers_obey_total_deadline(self):
        raw = b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}'
        with local_response([bytes([byte]) for byte in raw], pause=.02):
            started = time.monotonic()
            with self.assertRaises(HealthError) as error:
                request_raw(self.url, token='synthetic', timeout=.15)
            elapsed = time.monotonic() - started
        self.assertEqual(error.exception.code, 'OURA_REQUEST_TIMEOUT')
        self.assertLess(elapsed, .4)
    def test_redirect_is_returned_without_following_or_forwarding_bearer(self):
        raw = b'HTTP/1.1 302 Found\r\nLocation: https://example.invalid/leak\r\nContent-Length: 0\r\n\r\n'
        with local_response([raw]) as calls:
            response = request_raw(self.url, token='synthetic', timeout=1)
        self.assertEqual(response.status, 302)
        self.assertEqual(len(calls), 1)
        self.assertIn(b'Authorization: Bearer synthetic', calls[0])
    def test_complete_body_is_preserved_exactly(self):
        body = b'{ "data": [], "next_token": null }\n'
        raw = b'HTTP/1.1 200 OK\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body
        with local_response([raw]):
            response = request_raw(self.url, token='synthetic', timeout=1)
        self.assertEqual(response.body, body)
    def test_server_connection_close_keeps_body_readable(self):
        raw = b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 2\r\n\r\n{}'
        with local_response([raw[:-2], raw[-2:]], pause=.03):
            response = request_raw(self.url, token='synthetic', timeout=1)
        self.assertEqual(response.body, b'{}')
    def test_dns_child_deadline_kills_and_reaps_process(self):
        import subprocess
        from core.adapters.link.oura.transport import _resolve_addresses
        processes = []
        original = subprocess.Popen
        def spawn(*args, **kwargs):
            process = original(*args, **kwargs)
            processes.append(process)
            return process
        with patch('core.adapters.link.oura.transport._RESOLVE', 'import time;time.sleep(10)'), \
             patch('core.adapters.link.oura.transport.subprocess.Popen', side_effect=spawn):
            with self.assertRaises(TimeoutError):
                _resolve_addresses('api.ouraring.com', 443, time.monotonic() + .1, time.monotonic)
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].poll())
        self.assertTrue(processes[0].stdout.closed)
    def test_trickling_body_obeys_total_deadline(self):
        headers = b'HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\n'
        with local_response([headers] + [b'x'] * 20, pause=.02):
            started = time.monotonic()
            with self.assertRaises(HealthError) as error:
                request_raw(self.url, token='synthetic', timeout=.15)
            elapsed = time.monotonic() - started
        self.assertEqual(error.exception.code, 'OURA_REQUEST_TIMEOUT')
        self.assertLess(elapsed, .4)
    def test_connect_consumes_shared_budget_before_tls_or_request(self):
        from unittest.mock import Mock
        from core.adapters.link.oura.transport import _DeadlineHTTPSConnection
        clock = [0]
        raw = Mock()
        raw.connect.side_effect = lambda address: clock.__setitem__(0, 31)
        addresses = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('127.0.0.1',443))]
        with patch('core.adapters.link.oura.transport._resolve_addresses', return_value=addresses), \
             patch('core.adapters.link.oura.transport.socket.socket', return_value=raw):
            connection = _DeadlineHTTPSConnection('api.ouraring.com', deadline=30, clock=lambda:clock[0])
            with self.assertRaises(TimeoutError): connection.connect()
        raw.close.assert_called_once()
        self.assertIsNone(connection.sock)
    def test_tls_consumes_shared_budget_and_closes_socket(self):
        from unittest.mock import Mock
        from core.adapters.link.oura.transport import _DeadlineHTTPSConnection
        clock = [0]
        raw, secure = Mock(), Mock()
        context = ssl.create_default_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        def wrap(sock, *, server_hostname):
            self.assertEqual(server_hostname, 'api.ouraring.com')
            clock[0] = 31
            return secure
        addresses = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('127.0.0.1',443))]
        with patch('core.adapters.link.oura.transport._resolve_addresses', return_value=addresses), \
             patch('core.adapters.link.oura.transport.socket.socket', return_value=raw), \
             patch.object(ssl.SSLContext, 'wrap_socket', side_effect=wrap):
            connection = _DeadlineHTTPSConnection('api.ouraring.com', deadline=30, clock=lambda:clock[0])
            with self.assertRaises(TimeoutError): connection.connect()
        secure.close.assert_called_once()
        raw.close.assert_called_once()
    def test_foreign_endpoint_rejected_before_dns_or_network(self):
        with patch('core.adapters.link.oura.transport._resolve_addresses') as resolve:
            with self.assertRaises(HealthError) as error:
                request_raw('https://example.invalid/v2/usercollection/sleep', token='synthetic')
        self.assertEqual(error.exception.code, 'OURA_ENDPOINT_INVALID')
        resolve.assert_not_called()
