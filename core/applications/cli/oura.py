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


def guide(output_dir, *, language='en', open_browser=webbrowser.open):
    pages = {'zh': 'oura-registration-zh.html', 'en': 'oura-registration.html'}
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
        write('Enter a list number or Account ID.')


def select_ops(runtime, actor, *, read, write, interactive):
    setup = runtime.operations().accounts
    default = setup.default()
    if interactive and default is None:
        options = setup.initialization_options()
        selected = choose(options, read, write, prompt='First-time setup: select the default Account for the primary user: ') if options else None
        default = setup.initialize(default_account_id=selected.account_id if selected else None)
        write(f'Default primary user: {default.display_name} [{default.account_id}]')
    caller = actor or (default.account_id if default else None)
    ops = runtime.operations(caller, client='cli')
    ops.accounts.list()  # Validate caller before accepting any credentials.
    return ops


def bind(runtime, *, actor=None, account_id=None, port=8765, timeout=600, authorization_server=None,
         callback_path='/callback',
         read=read_line, secret=read_secret, write=write_line,
         open_browser=webbrowser.open, pause=time.sleep):
    if not 1 <= port <= 65535 or not 1 <= timeout <= 600:
        raise HealthError('INVALID_CALLBACK_OPTIONS', 'Use port 1–65535 and timeout 1–600 seconds')
    if callback_path not in ('/callback', '/oura/callback'):
        raise HealthError('INVALID_CALLBACK_OPTIONS', 'Use /callback or /oura/callback, exactly as registered with Oura')
    ops = select_ops(runtime, actor, read=read, write=write, interactive=True)
    accounts = ops.accounts.list()
    caller = next(a for a in accounts if a.account_id == ops.context.actor_account_id)
    if account_id in (None, 'self'):
        owner = choose(accounts, read, write, prompt='Select the data owner Account (Enter for the current caller): ', default=caller) if account_id is None else caller
    else:
        owner = next((a for a in accounts if a.account_id == account_id), None)
        if owner is None:
            raise HealthError('ACCOUNT_UNAVAILABLE', 'Target Account does not exist')
    write(f'Caller: {caller.display_name}; data owner: {owner.display_name} [{owner.account_id}]')
    write('Each Account connects to one Oura account. Sign in to the Oura account belonging to the data owner in your browser.')
    existing = ops.authorization.status('oura', account_id=owner.account_id)
    if existing:
        write(f"Existing Oura connection: {existing[0]['oura_user_id']}. You can only reauthorize the same account.")
    def display(message, role='muted'):
        write(styled(message, role))

    def enter_secret():
        while True:
            value = secret('Paste Client Secret (hidden input): ').strip()
            if value and all(ch.isprintable() and not ch.isspace() for ch in value):
                display('Confirm Client Secret: ' + mask_secret(value), 'warning')
                return value
            display('Secret must not be empty or contain whitespace or control characters. Paste it again.', 'warning')

    display('\n[1/3] Prepare Oura application credentials', 'heading')
    display('Oura Developer Platform: https://developer.ouraring.com/applications', 'link')
    redirect_uri = f'http://localhost:{port}{callback_path}'
    apps = ops.authorization.applications('oura')
    selected = None
    if apps:
        display('Saved applications found. You can reuse encrypted credentials:', 'success')
        for number, app in enumerate(apps, 1):
            write(f"{number}. Client ID: {app['client_id']}; server: {app['authorization_server']}")
        while True:
            answer = read('Press Enter to reuse application 1, enter a number, or enter n to configure a new application: ').strip()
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
        if read('Have you already registered an Oura application? [y/N]: ').strip().lower() not in ('y', 'yes'):
            result = guide(runtime.paths.output, open_browser=open_browser)
            display(f"Registration guide: {result['path']}", 'link')
            read('Follow the guide to create an application, then press Enter to continue (Ctrl-C to cancel): ')
        client_id = read('Paste Client ID (App ID): ').strip()
        client_secret = enter_secret()
    mode = authorization_server or 'legacy'
    display(f'Authorization server: {mode} (default: Cloud consent; use --oauth-server modern only when required by your application)', 'muted')
    if selected and selected['redirect_uri'] != redirect_uri:
        display(f"The saved callback is {selected['redirect_uri']}; this session will use {redirect_uri}. Check the URI registered with Oura.", 'warning')
    display(f'Register this exact Redirect URI in your Oura application: {redirect_uri}', 'warning')
    while True:
        confirmation = 'masked Secret and callback URI' if client_secret is not None else 'callback URI'
        answer = read(f'Check the {confirmation}: {redirect_uri}. Press Enter to confirm, or enter r to re-enter the Secret: ').strip().lower()
        if answer == 'r':
            client_secret = enter_secret()
        elif not answer:
            break
        else:
            display('Press Enter to confirm, or enter r to re-enter the Secret.', 'warning')
    display('Choose permissions on the Oura consent page. Personal information access is needed to identify the Oura user for this Account.', 'heading')
    if read('Continue to Oura and choose which data to share? [y/N]: ').strip().lower() not in ('y', 'yes'):
        raise HealthError('OAUTH_CANCELLED', 'Authorization cancelled')
    session = ops.authorization.prepare('oura', account_id=owner.account_id, client_id=client_id,
                                        client_secret=client_secret, redirect_uri=redirect_uri,
                                        authorization_server=mode)
    del client_secret
    state = parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
    confirmed = False
    try:
        with OAuthCallback(port=port, state=state, path=urlsplit(session['redirect_uri']).path, expected_issuers=session['expected_issuers'],
            complete=lambda **callback: ops.authorization.complete('oura', session['session_id'], account_id=owner.account_id, **callback)) as server:
            display('\n[2/3] Authorize your Oura account in the browser', 'heading')
            display('Sign in and authorize. If the browser does not open automatically, visit this URL:', 'warning')
            display(session['authorization_url'], 'link')
            for seconds in range(5, 0, -1):
                write(f'Opening the browser in {seconds} seconds...')
                pause(1)
            try:
                opened = open_browser(session['authorization_url'])
            except Exception:
                opened = False
            if not opened:
                write('The browser could not be opened automatically. Visit the URL above.')
            result = server.wait(timeout=timeout, report=lambda remaining: display(f'Waiting for the Oura authorization callback: {remaining} seconds remaining...'))
            confirmed = True
            display('\n[3/3] Account connection saved', 'heading')
            display(f'Connected successfully: Account {result.account_id}; connection {result.connection_id}', 'success')
            display('The browser page will attempt to close in 3 seconds. The temporary callback server will close in 5 seconds.', 'success')
            try:
                for remaining in range(5, 0, -1):
                    display(f'Closing the callback server in {remaining} seconds...')
                    pause(1)
            except KeyboardInterrupt:
                display('Closing the callback server. The saved connection will be kept.', 'muted')
        display('The temporary callback server is closed.', 'success')
        return result
    finally:
        # Leaves saved-token/bound sessions intact for explicit recovery.
        if not confirmed:
            try:
                ops.authorization.cancel('oura', session['session_id'], account_id=owner.account_id)
            except Exception:
                write('Could not mark the authorization session as cancelled. The temporary callback server is closed; check oura status or oura recover later.')
