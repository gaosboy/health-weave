import argparse
import json
import sys
from pathlib import Path
from datetime import date, timedelta
from ...bootstrap import bootstrap
from ...infrastructure.files import atomic_write
from ...language.models import HealthError, document
from ..commands import handle_request, run_analysis


START, END = '2026-01-01T00:00:00Z', '2026-01-04T00:00:00Z'


def demo(runtime):
    session_file = runtime.paths.data / 'demo-session.json'
    if session_file.exists():
        session = json.loads(session_file.read_text())
        ops = runtime.operations(session['actor_account_id'], client='demo')
        ops.accounts.list()
    else:
        dad = runtime.operations().accounts.create('Demo Dad')
        ops = runtime.operations(dad.account_id, client='demo')
        mom = ops.accounts.create('Demo Mom')
        session = {'actor_account_id': dad.account_id, 'account_id': mom.account_id}
        atomic_write(session_file, json.dumps(session).encode())
    connection = ops.connections.connect('demo', account_id=session['account_id'])
    result = ops.sync.run(account_id=session['account_id'], connection_id=connection.connection_id, start=START, end=END)
    if result['status'] != 'succeeded':
        return {'synthetic': True, **session, 'sync': result, 'status': 'failed'}
    analysis = run_analysis(ops, runtime.paths, account_id=session['account_id'], start=START, end=END)
    return {'synthetic': True, **session, 'connection_id': connection.connection_id,
            'runtime_dir': str(runtime.paths.root), 'sync': result, 'analysis': analysis, 'status': 'succeeded'}


def item_list(value):
    values = value.split(',')
    if not all(values):
        raise argparse.ArgumentTypeError('Use comma-separated nonempty resource names')
    return values


def sync_options(command):
    command.add_argument('--mode', choices=('range', 'full', 'incremental'), default='range')
    command.add_argument('--items', type=item_list, help='Comma-separated resources; omitted selects all source resources')
    command.add_argument('--overlap-days', type=int, default=7, help='Incremental lookback; older corrections need range/full backfill')
    command.add_argument('--timezone', default='UTC', help='IANA timezone for date-to-sample boundaries')


def sync_params(args):
    end = args.end
    if end is not None and len(end) == 10:
        try:
            end = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
        except ValueError:
            raise HealthError('INVALID_TIME', 'Use a valid ISO end date') from None
    return dict(start=args.start, end=end, mode=args.mode, items=args.items,
                overlap_days=args.overlap_days, timezone=args.timezone)


def oura_sync_scope(ops, args):
    """Resolve target ownership independently from the calling Account."""
    owner = args.account.strip() if args.account is not None else None
    if not owner:
        default = ops.accounts.default()
        if default is None:
            raise HealthError('DEFAULT_ACCOUNT_REQUIRED', 'Specify --account ACCOUNT_ID or configure a default Account before syncing Oura')
        owner = default.account_id
    connections = [connection for connection in ops.connections.list(account_id=owner)
                   if connection.source == 'oura' and connection.status == 'active']
    if args.connection:
        connections = [connection for connection in connections if connection.connection_id == args.connection]
        if not connections:
            raise HealthError('CONNECTION_SCOPE', 'Oura connection does not belong to the selected Account or is inactive')
    if len(connections) != 1:
        raise HealthError('CONNECTION_REQUIRED', 'The selected Account needs an active Oura binding before synchronization')
    return {'account_id': owner, 'connection_id': connections[0].connection_id}


def parser():
    result = argparse.ArgumentParser(prog='health-weave', description='Local health system with synthetic sources and serial Oura channel synchronization.')
    result.add_argument('--runtime-dir', type=Path)
    result.add_argument('--output-dir', type=Path)
    result.add_argument('--actor', help='Calling Account ID; distinct from the data Owner')
    result.add_argument('--demo-keys', action='store_true', help='Use file keys for synthetic sources only; not for real health data')
    commands = result.add_subparsers(dest='command', required=True)
    apple = commands.add_parser('apple-health').add_subparsers(dest='apple_command', required=True)
    serve = apple.add_parser('serve', help='Receive Apple Health pages over trusted local HTTP')
    serve.add_argument('--host', default='127.0.0.1', help='Loopback or a specific trusted private IPv4 address')
    serve.add_argument('--port', type=int, default=8765)
    serve.add_argument('--token-file', type=Path, required=True, help='New private pairing file')
    serve.add_argument('--namespace', default='local', help='Apple developer identity namespace')
    commands.add_parser('init')
    commands.add_parser('demo', help='Run the synthetic end-to-end example, using demo-only file keys')
    commands.add_parser('sources')
    oura = commands.add_parser('oura', help='Bind Oura accounts and synchronize channel health data').add_subparsers(dest='oura_command', required=True)
    binding = oura.add_parser('bind', help='Run in a user-controlled interactive terminal')
    binding.add_argument('--account', help='Owner Account ID or self; otherwise choose interactively')
    binding.add_argument('--port', type=int, default=8765)
    binding.add_argument('--callback-path', choices=('/callback', '/oura/callback'), default='/callback',
                         help='Registered callback path; defaults to /callback, matching OuraApp')
    binding.add_argument('--timeout', type=int, default=600)
    binding.add_argument('--oauth-server', choices=('modern', 'legacy'), help='Oura authorization server; defaults to legacy Cloud consent, including saved applications')
    oura_sync = oura.add_parser('sync', help='Serial range/full/incremental sync; date ends include the named day')
    oura_sync.add_argument('--account', nargs='?', default=None, help='Owner Account ID or self; omitted or empty uses the default Account, independently of --actor')
    oura_sync.add_argument('--connection')
    oura_sync.add_argument('--json', action='store_true', help='Print structured JSON instead of human progress and summary')
    oura_sync.add_argument('--start', help='ISO date or aware timestamp; required for range/full')
    oura_sync.add_argument('--end', help='Inclusive ISO date or exclusive aware timestamp; range requires end')
    sync_options(oura_sync)
    for name in ('status', 'recover'):
        oura.add_parser(name).add_argument('--account', default='self')
    oura.add_parser('diagnose-application', help='Authenticate twice with synthetic invalid codes; requires explicit user authorization').add_argument('--client-id', required=True)
    oura.add_parser('guide').add_argument('--language', choices=('en', 'zh'), default='en')
    accounts = commands.add_parser('accounts').add_subparsers(dest='account_command', required=True)
    accounts.add_parser('list')
    accounts.add_parser('create').add_argument('display_name')
    dashboard = commands.add_parser('dashboard', help='Export a private offline Chinese dashboard')
    dashboard.add_argument('--account', default='self', help='Target Owner Account ID or self')
    dashboard.add_argument('--timezone', help='IANA timezone (default: system local time)')
    for name in ['connect', 'sync', 'query', 'profile', 'analyze', 'recover', 'explain', 'purge']:
        command = commands.add_parser(name)
        if name == 'sync':
            command.add_argument('--account', nargs='?', default=None, help='Target Owner Account ID or self; Oura uses the default Account when omitted or empty')
        else:
            command.add_argument('--account', default='self', help='Target Owner Account ID or self')
        if name == 'connect':
            command.add_argument('source')
        if name in ['sync', 'purge']:
            command.add_argument('--connection', required=name == 'purge')
        if name == 'sync':
            command.add_argument('--source')
            sync_options(command)
        if name in ['sync', 'query', 'analyze']:
            command.add_argument('--start', required=name == 'analyze')
            command.add_argument('--end', required=name == 'analyze')
        if name == 'query':
            command.add_argument('--entity', default='observation')
            command.add_argument('--limit', type=int, default=1000)
            command.add_argument('--cursor')
        if name == 'explain':
            command.add_argument('entity_id')
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    oura_sync = args.command == 'oura' and args.oura_command == 'sync'
    console = None
    interrupted = False
    if oura_sync and not args.json:
        from .sync_output import SyncConsole
        console = SyncConsole()
    try:
        if args.command == 'oura' and args.oura_command == 'bind':
            if not sys.stdin.isatty():
                raise HealthError('INTERACTIVE_TERMINAL_REQUIRED', 'Run health-weave oura bind directly in a user-controlled terminal; never pipe secrets or send them through chat')
            if args.demo_keys:
                raise HealthError('REAL_SOURCE_KEYS_REQUIRED', 'Remove --demo-keys before binding Oura')
        runtime = bootstrap(args.runtime_dir, output_dir=args.output_dir, demo_keys=args.demo_keys or args.command == 'demo')
        caller = args.actor
        if caller is None and args.command not in ('init', 'demo'):
            default = runtime.operations().accounts.default()
            caller = default.account_id if default else None
        ops = runtime.operations(caller, client='cli')
        if args.command == 'apple-health':
            try:
                ops.serve_receiver('apple_health', host=args.host, port=args.port,
                                   token_file=args.token_file, namespace=args.namespace)
            except KeyboardInterrupt:
                return 130
            return 0
        if args.command == 'oura':
            from .oura import bind, guide, select_ops, read_line, write_line
            if args.oura_command == 'guide':
                result = guide(runtime.paths.output, language=args.language)
            elif args.oura_command == 'bind':
                result = bind(runtime, actor=args.actor, account_id=args.account, port=args.port, timeout=args.timeout,
                              authorization_server=args.oauth_server, callback_path=args.callback_path)
            else:
                ops = select_ops(runtime, args.actor, read=read_line, write=write_line, interactive=False)
                if args.oura_command == 'sync':
                    scope = oura_sync_scope(ops, args)
                    if console:
                        owner = ops.context.actor_account_id if scope['account_id'] == 'self' else scope['account_id']
                        console.start(account_id=owner, actor_account_id=ops.context.actor_account_id,
                                      mode=args.mode, start=args.start, end=args.end, timezone=args.timezone)
                    result = ops.sync.run(source='oura', **scope, **sync_params(args), progress=console.event if console else None)
                elif args.oura_command == 'diagnose-application':
                    result = ops.authorization.diagnose_application('oura', client_id=args.client_id)
                else:
                    operation = ops.authorization.status if args.oura_command == 'status' else ops.authorization.recover
                    result = operation('oura', account_id=args.account)
            response = {'ok': True, 'result': result}
        elif args.command == 'dashboard':
            from ..dashboard import export_dashboard
            response = {'ok': True, 'result': export_dashboard(ops, runtime.paths, args.account, args.timezone)}
        elif args.command == 'init':
            response = {'ok': True, 'result': {'runtime_dir': str(runtime.paths.root), 'status': 'ready'}}
        elif args.command == 'demo':
            response = {'ok': True, 'result': demo(runtime)}
        else:
            params = {}
            name = args.command
            if name == 'accounts':
                operation = 'accounts.' + args.account_command
                if args.account_command == 'create':
                    params['display_name'] = args.display_name
            elif name == 'sources':
                operation = 'sources.list'
            else:
                params['account_id'] = args.account
                operation = {'connect': 'connections.connect', 'sync': 'sync.run', 'query': 'health.query', 'profile': 'health.profile',
                             'analyze': 'analysis.run', 'recover': 'sync.recover', 'explain': 'health.explain', 'purge': 'data.purge_connection'}[name]
                if name == 'connect':
                    params['source'] = args.source
                if name in ['sync', 'purge']:
                    params['connection_id'] = args.connection
                if name == 'sync':
                    params['source'] = args.source
                    params.update(sync_params(args))
                    if args.source == 'oura':
                        params.update(oura_sync_scope(ops, args))
                    elif args.account is None:
                        params['account_id'] = 'self'
                if name in ['query', 'analyze']:
                    params.update(start=args.start, end=args.end)
                if name == 'query':
                    params.update(entity=args.entity, limit=args.limit, cursor=args.cursor)
                if name == 'explain':
                    params['entity_id'] = args.entity_id
            response = handle_request(ops, runtime.paths, {'operation': operation, 'params': params})
    except (KeyboardInterrupt, EOFError):
        interrupted = oura_sync
        error = (HealthError('SYNC_INTERRUPTED', 'Synchronization interrupted; committed channel pages are retained') if oura_sync else
                 HealthError('OAUTH_CANCELLED', 'Interactive operation cancelled; temporary callback service closed'))
        response = {'ok': False, 'error': error.to_dict()}
    except HealthError as error:
        response = {'ok': False, 'error': error.to_dict()}
    except Exception:
        response = {'ok': False, 'error': HealthError('RUNTIME_UNAVAILABLE', 'Runtime could not be opened; verify paths, dependencies and keys').to_dict()}
    if console:
        console.result(response)
    else:
        print(json.dumps(document(response), ensure_ascii=False, sort_keys=True))
    result = response.get('result')
    failed = isinstance(result, dict) and result.get('status') in ('failed', 'partial')
    return 130 if interrupted else 0 if response['ok'] and not failed else 1
