"""Interactive user-controlled binding; all provider access uses public operations."""
import getpass
import os
from importlib.resources import files
import sys
import time
from urllib.parse import parse_qs, urlsplit
import warnings
import webbrowser
from ...infrastructure.files import atomic_write
from ...infrastructure.oauth_callback import OAuthCallback
from ...language.models import HealthError


def guide(output_dir, *, language='zh', open_browser=webbrowser.open):
    pages = {'zh': 'oura-registration.html', 'en': 'oura-registration-en.html'}
    if language not in pages:
        raise HealthError('INVALID_GUIDE_LANGUAGE', 'Choose zh or en for the Oura registration guide')
    source = files('core.resources')
    destination = output_dir / 'guides'
    assets = [*pages.values(), 'oura-registration.css',
              *(f'imgs/img-{number}.png' for number in range(1, 5))]
    for name in assets:
        atomic_write(destination / name, source.joinpath(name).read_bytes())
    path = destination / pages[language]
    try:
        opened = bool(open_browser(path.as_uri()))
    except Exception:
        opened = False
    return {'path': str(path), 'opened': opened}


def mask_secret(value):
    """Display only a confirmation hint, never a complete short credential."""
    return value[:4] + '-********-' + value[-4:] if len(value) > 8 else '********'


def styled(message, role, *, stream=None):
    stream = sys.stderr if stream is None else stream
    if not stream.isatty() or 'NO_COLOR' in os.environ or os.environ.get('TERM') == 'dumb':
        return message
    styles = {'heading': '1;36', 'link': '4;36', 'success': '1;32',
              'warning': '1;33', 'error': '1;31', 'muted': '2'}
    return f'\033[{styles[role]}m{message}\033[0m'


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


def bind(runtime, *, actor=None, account_id=None, port=8765, timeout=600, authorization_server=None,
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
    def display(message, role='muted'):
        write(styled(message, role))

    def enter_secret():
        while True:
            value = secret('粘贴 Client Secret（隐藏输入）：').strip()
            if value and all(ch.isprintable() and not ch.isspace() for ch in value):
                display('Client Secret 确认：' + mask_secret(value), 'warning')
                return value
            display('Secret 不能为空或包含空白、控制字符，请重新粘贴。', 'warning')

    display('\n[1/3] 准备 Oura 应用凭据', 'heading')
    display('Oura 开发者平台：https://developer.ouraring.com/applications', 'link')
    redirect_uri = f'http://localhost:{port}/oura/callback'
    apps = ops.authorization.applications('oura')
    selected = None
    if apps:
        display('已找到本机保存的应用，可复用加密凭据：', 'success')
        for number, app in enumerate(apps, 1):
            write(f"{number}. Client ID: {app['client_id']}；服务器：{app['authorization_server']}")
        while True:
            answer = read('回车复用第 1 个应用，或输入编号；输入 n 配置新应用：').strip()
            if answer.lower() == 'n':
                break
            if answer == '':
                selected = apps[0]
                break
            if answer.isdigit() and 1 <= int(answer) <= len(apps):
                selected = apps[int(answer)-1]
                break
    if selected:
        client_id, client_secret = selected['client_id'], None
    else:
        if read('是否已有注册的 Oura 应用？[y/N]：').strip().lower() not in ('y', 'yes', '是'):
            result = guide(runtime.paths.output, open_browser=open_browser)
            display(f"注册指引：{result['path']}", 'link')
            read('请按指引创建应用，完成后回车继续（Ctrl-C 取消）：')
        client_id = read('粘贴 Client ID（App ID）：').strip()
        client_secret = enter_secret()
    mode = authorization_server or (selected['authorization_server'] if selected else 'modern')
    display(f'授权服务器：{mode}（新平台使用 modern；旧应用可使用 --oauth-server legacy）', 'muted')
    display(f'在 Oura 应用中登记完全一致的 Redirect URI：{redirect_uri}', 'warning')
    while True:
        confirmation = 'Secret 掩码和回调' if client_secret is not None else '回调'
        answer = read(f'请核对 {confirmation} {redirect_uri}，回车确认；输入 r 重新输入 Secret：').strip().lower()
        if answer == 'r':
            client_secret = enter_secret()
        elif not answer:
            break
        else:
            display('请回车确认，或输入 r 重新输入 Secret。', 'warning')
    if read('将为上述 Account 请求 personal 权限以确认 Oura 用户 ID，是否继续？[y/N]：').strip().lower() not in ('y', 'yes', '是'):
        raise HealthError('OAUTH_CANCELLED', 'Authorization cancelled')
    session = ops.authorization.prepare('oura', account_id=owner.account_id, client_id=client_id,
                                        client_secret=client_secret, redirect_uri=redirect_uri,
                                        authorization_server=mode)
    del client_secret
    state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
    confirmed = False
    try:
        with OAuthCallback(port=port, state=state, path='/oura/callback', expected_issuer=session['expected_issuer'],
            complete=lambda **callback: ops.authorization.complete('oura', session['session_id'], account_id=owner.account_id, **callback)) as server:
            display('\n[2/3] 在浏览器中授权 Oura 账号', 'heading')
            display('请登录并授权；若浏览器没有自动打开，请手动访问以下 URL：', 'warning')
            display(session['authorization_url'], 'link')
            for seconds in range(5, 0, -1):
                write(f'{seconds} 秒后打开浏览器…')
                pause(1)
            try:
                opened = open_browser(session['authorization_url'])
            except Exception:
                opened = False
            if not opened:
                write('未能自动打开浏览器，请手动访问上方 URL。')
            result = server.wait(timeout=timeout, report=lambda remaining: display(f'等待 Oura 授权回调，剩余 {remaining} 秒…'))
            confirmed = True
            display('\n[3/3] 账号已保存', 'heading')
            display(f'绑定成功：Account {result.account_id}；连接 {result.connection_id}', 'success')
            display('浏览器页面将在 3 秒后尝试关闭，临时回调服务将在 5 秒后关闭。', 'success')
            try:
                for remaining in range(5, 0, -1):
                    display(f'{remaining} 秒后关闭回调服务…')
                    pause(1)
            except KeyboardInterrupt:
                display('正在关闭回调服务，已保存的绑定会保留。', 'muted')
        display('临时回调服务已关闭。', 'success')
        return result
    finally:
        # Leaves saved-token/bound sessions intact for explicit recovery.
        if not confirmed:
            try:
                ops.authorization.cancel('oura', session['session_id'], account_id=owner.account_id)
            except Exception:
                write('未能更新授权会话的取消状态；临时回调已关闭，可稍后检查 oura status 或 recover。')
