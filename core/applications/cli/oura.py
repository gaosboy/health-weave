"""Interactive user-controlled binding; all provider access uses public operations."""
import getpass
from importlib.resources import files
import sys
import time
from urllib.parse import parse_qs, urlsplit
import warnings
import webbrowser
from ...infrastructure.files import atomic_write
from ...infrastructure.oauth_callback import OAuthCallback
from ...language.models import HealthError


def guide(output_dir, *, open_browser=webbrowser.open):
    path = output_dir / 'guides/oura-registration.html'
    atomic_write(path, files('core.applications.resources').joinpath('oura-registration.html').read_bytes())
    try:
        opened = bool(open_browser(path.as_uri()))
    except Exception:
        opened = False
    return {'path': str(path), 'opened': opened}


def write_line(value):
    print(value, file=sys.stderr, flush=True)


def read_line(prompt):
    write_line(prompt)
    return input().strip()


def read_secret(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise HealthError('SECURE_INPUT_UNAVAILABLE', 'Open a local interactive terminal to enter the Client Secret without echo') from None


def choose(accounts, read, write, *, prompt, default=None):
    for number, account in enumerate(accounts, 1):
        write(f'{number}. {account.display_name} [{account.account_id}]')
    while True:
        answer = read(prompt).strip()
        if not answer and default:
            return default
        for number, account in enumerate(accounts, 1):
            if answer in (str(number), account.account_id):
                return account
        write('请输入列表编号或 Account ID。')


def select_ops(runtime, actor, *, read, write, interactive):
    setup = runtime.operations().accounts
    default = setup.default()
    if interactive and default is None:
        options = setup.initialization_options()
        selected = choose(options, read, write, prompt='首次设置：请选择智能体主用户的默认 Account：') if options else None
        default = setup.initialize(default_account_id=selected.account_id if selected else None)
        write(f'默认主用户：{default.display_name} [{default.account_id}]')
    caller = actor or (default.account_id if default else None)
    ops = runtime.operations(caller, client='cli')
    ops.accounts.list()  # Validate caller before accepting any credentials.
    return ops


def bind(runtime, *, actor=None, account_id=None, port=8765, timeout=600,
         read=read_line, secret=read_secret, write=write_line,
         open_browser=webbrowser.open, pause=time.sleep):
    if not 1 <= port <= 65535 or not 1 <= timeout <= 600:
        raise HealthError('INVALID_CALLBACK_OPTIONS', 'Use port 1–65535 and timeout 1–600 seconds')
    ops = select_ops(runtime, actor, read=read, write=write, interactive=True)
    accounts = ops.accounts.list()
    caller = next(a for a in accounts if a.account_id == ops.context.actor_account_id)
    if account_id in (None, 'self'):
        owner = choose(accounts, read, write, prompt='选择数据所属 Account（回车选择当前调用者）：', default=caller) if account_id is None else caller
    else:
        owner = next((a for a in accounts if a.account_id == account_id), None)
        if owner is None:
            raise HealthError('ACCOUNT_UNAVAILABLE', 'Target Account does not exist')
    write(f'调用者：{caller.display_name}；数据所属：{owner.display_name} [{owner.account_id}]')
    write('每个 Account 关联一个 Oura 账号。请在浏览器中登录数据所属用户的 Oura 账号。')
    existing = ops.authorization.status('oura', account_id=owner.account_id)
    if existing:
        write(f"已有 Oura 绑定 {existing[0]['oura_user_id']}，本次只能为相同账号重新授权。")
    redirect_uri = f'http://localhost:{port}/oura/callback'
    write(f'在 Oura 应用中登记完全一致的 Redirect URI：{redirect_uri}')
    if read('是否已有注册的 Oura 应用？[y/N]：').strip().lower() not in ('y', 'yes', '是'):
        result = guide(runtime.paths.output, open_browser=open_browser)
        write(f"注册指引：{result['path']}")
        read('请按指引创建应用，完成后回车继续（Ctrl-C 取消）：')
    client_id = read('粘贴 Client ID（App ID）：').strip()
    client_secret = secret('粘贴 Client Secret（隐藏输入）：')
    read(f'确认应用登记的回调是 {redirect_uri}，回车继续：')
    if read('将为上述 Account 请求 personal 权限以确认 Oura 用户 ID，是否继续？[y/N]：').strip().lower() not in ('y', 'yes', '是'):
        raise HealthError('OAUTH_CANCELLED', 'Authorization cancelled')
    session = ops.authorization.prepare('oura', account_id=owner.account_id, client_id=client_id,
                                        client_secret=client_secret, redirect_uri=redirect_uri)
    del client_secret
    state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
    confirmed = False
    try:
        with OAuthCallback(port=port, state=state, path='/oura/callback',
            complete=lambda **callback: ops.authorization.complete('oura', session['session_id'], account_id=owner.account_id, **callback)) as server:
            write('请登录并授权；若浏览器没有自动打开，请手动访问以下 URL：')
            write(session['authorization_url'])
            for seconds in range(5, 0, -1):
                write(f'{seconds} 秒后打开浏览器…')
                pause(1)
            try:
                opened = open_browser(session['authorization_url'])
            except Exception:
                opened = False
            if not opened:
                write('未能自动打开浏览器，请手动访问上方 URL。')
            result = server.wait(timeout=timeout)
            confirmed = True
        write('绑定成功：令牌已保存，本地连接已确认，临时回调服务已关闭。')
        return result
    finally:
        # Leaves saved-token/bound sessions intact for explicit recovery.
        if not confirmed:
            try:
                ops.authorization.cancel('oura', session['session_id'], account_id=owner.account_id)
            except Exception:
                write('未能更新授权会话的取消状态；临时回调已关闭，可稍后检查 oura status 或 recover。')
