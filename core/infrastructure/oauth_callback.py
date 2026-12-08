"""Single-use loopback OAuth receiver with an explicit socket lifecycle."""
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit
from ..language.models import HealthError


class OAuthCallback:
    def __init__(self, *, port, state, complete, path='/callback'):
        self.state, self.complete, self.path = state, complete, path
        self.done, self.result, self.error = False, None, None
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                self.request.settimeout(2)
                super().setup()

            def log_message(self, *args):
                pass  # The request URL contains an authorization code.

            def reply(self, status, text):
                body = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                        '<title>Health Weave</title><h1>Health Weave</h1><p>' + text + '</p></html>').encode()
                self.send_response(status)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (OSError, TimeoutError):
                    pass

            def do_GET(self):
                parsed = urlsplit(self.path)
                if self.headers.get('Host') != f'localhost:{receiver.port}':
                    self.reply(400, '无效的回调主机。请返回终端。')
                    return
                if parsed.path != receiver.path:
                    self.reply(404, '没有此页面。请返回终端。')
                    return
                try:
                    if len(self.path) > 8192:
                        raise ValueError()
                    params = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=12)
                    if any(len(v) != 1 for v in params.values()):
                        raise ValueError()
                    state = params.get('state', [''])[0]
                    if not secrets.compare_digest(state.encode(), receiver.state.encode()):
                        raise ValueError()
                    code, error = params.get('code', [''])[0], params.get('error', [''])[0]
                    if bool(code) == bool(error):
                        raise ValueError()
                except ValueError:
                    self.reply(400, '回调参数或 state 无效。原授权仍在等待，请返回原授权页面。')
                    return
                try:
                    callback = dict(state=state, code=code or None, error=error or None)
                    if 'iss' in params:
                        callback['issuer'] = params['iss'][0]
                    receiver.result = receiver.complete(**callback)
                except HealthError as exc:
                    receiver.error = exc
                except Exception:
                    receiver.error = HealthError('AUTHORIZATION_SAVE_FAILED', 'Binding could not be confirmed; run oura recover or authorize again')
                receiver.done = True
                if receiver.error:
                    self.reply(400, '绑定尚未完成。请返回终端查看错误和恢复方法。')
                else:
                    self.reply(200, '绑定成功，授权已安全保存。临时服务即将关闭，可以关闭此页面。')

        try:
            self.server = HTTPServer(('127.0.0.1', port), Handler)
        except OSError:
            raise HealthError('CALLBACK_PORT_UNAVAILABLE', 'Callback port is unavailable; choose --port and register the matching URI with Oura') from None
        self.port = self.server.server_port

    def wait(self, *, timeout=600):
        deadline = time.monotonic() + timeout
        while not self.done:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise HealthError('OAUTH_TIMEOUT', 'Authorization timed out; run oura bind again')
            self.server.timeout = min(0.25, remaining)
            self.server.handle_request()
        if self.error:
            raise self.error
        return self.result

    def close(self):
        self.server.server_close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
