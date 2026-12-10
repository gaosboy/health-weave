"""Short-lived loopback receiver; credential persistence runs on the wait caller."""
from html import escape
import math
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from ..language.models import HealthError

PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Health Weave · 授权结果</title>
<style nonce="__NONCE__">body{font-family:system-ui,sans-serif;background:#f5f8fc;color:#16344b;display:grid;place-items:center;min-height:100vh;margin:0}main{padding:32px;max-width:520px}p{line-height:1.8}small{color:#526b7d}</style></head>
<body><main><small>HEALTH WEAVE / OURA</small><h1>__HEADING__</h1><p>__MESSAGE__</p>__CLOSE__</main></body></html>'''
CLOSE = '''<p>此页面将在 <span id="countdown">3</span> 秒后尝试关闭。若浏览器阻止，请手动关闭标签页。</p>
<script nonce="__NONCE__">history.replaceState(null,'',location.pathname);
let seconds=3;const timer=setInterval(()=>{seconds-=1;document.getElementById('countdown').textContent=seconds;
if(seconds<=0){clearInterval(timer);window.close();}},1000);</script>'''


class OAuthCallback:
    def __init__(self, *, port, state, complete, path='/callback', expected_issuer=None, expected_issuers=None):
        accepted_issuers = (frozenset(expected_issuers) if expected_issuers is not None else
                            frozenset((expected_issuer,)) if expected_issuer is not None else None)
        self.state, self.complete, self.path = state, complete, path
        self.done, self.result, self.error = False, None, None
        self._callback = None
        self._shutdown_complete = False
        self._ready, self._finished, self._closed = threading.Event(), threading.Event(), threading.Event()
        self._lock = threading.Lock()
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                self.request.settimeout(0.5)
                super().setup()

            def log_message(self, *args):
                pass  # Callback URLs contain one-use authorization codes.

            def reply(self, status, text):
                nonce = secrets.token_urlsafe(24)
                body = PAGE.replace('__HEADING__', '绑定成功' if status == 200 else '绑定尚未完成')
                body = body.replace('__MESSAGE__', escape(text)).replace('__CLOSE__', CLOSE if status == 200 else '')
                body = body.replace('__NONCE__', nonce).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('Content-Security-Policy', f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; frame-ancestors 'none'; base-uri 'none'")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def do_GET(self):
                if self.headers.get('Host') != f'localhost:{receiver.port}':
                    self.reply(400, '无效的回调主机。请返回终端。')
                    return
                try:
                    parsed = urlsplit(self.path)
                    if parsed.path != receiver.path:
                        self.reply(404, '没有此页面。请返回终端。')
                        return
                    if len(self.path) > 8192:
                        raise ValueError()
                    params = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=12)
                    if any(len(v) != 1 for v in params.values()):
                        raise ValueError()
                    state = params.get('state', [''])[0]
                    if not secrets.compare_digest(state.encode(), receiver.state.encode()):
                        raise ValueError()
                    if accepted_issuers is not None and 'iss' in params and params['iss'][0] not in accepted_issuers:
                        raise ValueError()
                    code, error = params.get('code', [''])[0], params.get('error', [''])[0]
                    if bool(code) == bool(error):
                        raise ValueError()
                except ValueError:
                    self.reply(400, '回调参数、state 或授权服务器无效。原授权仍在等待，请返回原授权页面。')
                    return
                callback = dict(state=state, code=code or None, error=error or None)
                if 'iss' in params:
                    callback['issuer'] = params['iss'][0]
                with receiver._lock:
                    if receiver._callback is None:
                        receiver._callback = callback
                        receiver._ready.set()
                    elif receiver._callback != callback:
                        self.reply(409, '此授权会话已收到另一份回调，请返回终端确认结果。')
                        return
                # HTTP threads only receive/respond. wait() owns protocol and writes.
                receiver._finished.wait()
                if receiver.error or not receiver.done:
                    guidance = {
                        'OAUTH_SCOPE_INVALID': '平台拒绝了授权权限。请检查应用配置及授权服务器，返回终端重新绑定并在 Oura 页面选择权限。',
                        'OAUTH_DENIED': '授权被拒绝。请返回终端重新开始，并在授权页确认允许访问。',
                        'OAUTH_REQUEST_INVALID': '授权请求无效。请核对应用 Client ID、回调地址和授权服务器。',
                        'OAUTH_TOKEN_CLIENT_INVALID': '令牌交换时应用凭据被拒绝。请核对 Client ID 和 Secret，可返回终端输入 r 重新填写 Secret。',
                        'OAUTH_TOKEN_UNAUTHORIZED': '令牌交换认证失败。请检查应用 Secret 与客户端认证方式。',
                        'OAUTH_TOKEN_GRANT_INVALID': '授权码或 PKCE 校验失败。请重新开始绑定，不要刷新或重用旧回调。',
                        'OAUTH_IDENTITY_UNAUTHORIZED': '令牌已保存，但用户身份查询拒绝了此令牌。请返回终端查看详情。',
                    }
                    if receiver.error:
                        text = receiver.error.code + '：' + guidance.get(receiver.error.code, '请返回终端查看错误和恢复方法。')
                    else:
                        text = '绑定尚未完成。请返回终端查看错误和恢复方法。'
                    self.reply(400, text)
                else:
                    self.reply(200, '授权已安全保存，本地连接已确认。请返回终端查看账号；临时服务即将关闭。')

        try:
            self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        except OSError:
            raise HealthError('CALLBACK_PORT_UNAVAILABLE', 'Callback port is unavailable; choose --port and register the matching URI with Oura') from None
        self.port = self.server.server_port
        self._thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        self._thread.start()

    def wait(self, *, timeout=600, report=None):
        deadline, next_report = time.monotonic() + timeout, 0
        while not self._ready.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise HealthError('OAUTH_TIMEOUT', 'Authorization timed out; run oura bind again')
            if report and time.monotonic() >= next_report:
                report(math.ceil(remaining))
                next_report = time.monotonic() + 2
            self._ready.wait(min(0.1, remaining))
        if self._closed.is_set():
            raise HealthError('OAUTH_CANCELLED', 'Callback receiver was closed')
        if time.monotonic() >= deadline and not self.done:
            raise HealthError('OAUTH_TIMEOUT', 'Authorization timed out; run oura bind again')
        if not self.done:
            try:
                self.result = self.complete(**self._callback)
            except HealthError as error:
                self.error = error
            except (KeyboardInterrupt, SystemExit):
                self.error = HealthError('OAUTH_CANCELLED', 'Binding interrupted; run oura recover if tokens were saved')
                raise
            except Exception:
                self.error = HealthError('AUTHORIZATION_SAVE_FAILED', 'Binding could not be confirmed; run oura recover or authorize again')
            finally:
                self.done = True
                self._finished.set()
        if self.error:
            raise self.error
        return self.result

    def close(self):
        if self._shutdown_complete:
            return
        self._closed.set()
        self._finished.set()
        # Finish the bounded cleanup even when Ctrl-C arrives during shutdown.
        # The interrupted binding exception still propagates from its caller.
        for cleanup in (self.server.shutdown, self._thread.join, self.server.server_close):
            while True:
                try:
                    cleanup()
                    break
                except KeyboardInterrupt:
                    continue
        self._shutdown_complete = True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
