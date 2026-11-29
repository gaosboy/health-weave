import argparse
import json
from pathlib import Path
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


def parser():
    result = argparse.ArgumentParser(prog='health-weave', description='Local multi-source health system; built-in sources are synthetic.')
    result.add_argument('--runtime-dir', type=Path)
    result.add_argument('--output-dir', type=Path)
    result.add_argument('--actor', help='Calling Account ID; distinct from the data Owner')
    result.add_argument('--demo-keys', action='store_true', help='Use file keys for synthetic sources only; not for real health data')
    commands = result.add_subparsers(dest='command', required=True)
    commands.add_parser('init')
    commands.add_parser('demo', help='Run the synthetic end-to-end example, using demo-only file keys')
    commands.add_parser('sources')
    accounts = commands.add_parser('accounts').add_subparsers(dest='account_command', required=True)
    accounts.add_parser('list')
    accounts.add_parser('create').add_argument('display_name')
    for name in ['connect', 'sync', 'query', 'analyze', 'recover', 'explain', 'purge']:
        command = commands.add_parser(name)
        command.add_argument('--account', default='self', help='Target Owner Account ID or self')
        if name == 'connect':
            command.add_argument('source')
        if name in ['sync', 'purge']:
            command.add_argument('--connection', required=name == 'purge')
        if name == 'sync':
            command.add_argument('--source')
        if name in ['sync', 'query', 'analyze']:
            command.add_argument('--start', required=name in ['sync', 'analyze'])
            command.add_argument('--end', required=name in ['sync', 'analyze'])
        if name == 'explain':
            command.add_argument('entity_id')
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        runtime = bootstrap(args.runtime_dir, output_dir=args.output_dir, demo_keys=args.demo_keys or args.command == 'demo')
        ops = runtime.operations(args.actor, client='cli')
        if args.command == 'init':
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
                operation = {'connect': 'connections.connect', 'sync': 'sync.run', 'query': 'health.query',
                             'analyze': 'analysis.run', 'recover': 'sync.recover', 'explain': 'health.explain', 'purge': 'data.purge_connection'}[name]
                if name == 'connect':
                    params['source'] = args.source
                if name in ['sync', 'purge']:
                    params['connection_id'] = args.connection
                if name == 'sync':
                    params['source'] = args.source
                if name in ['sync', 'query', 'analyze']:
                    params.update(start=args.start, end=args.end)
                if name == 'explain':
                    params['entity_id'] = args.entity_id
            response = handle_request(ops, runtime.paths, {'operation': operation, 'params': params})
    except HealthError as error:
        response = {'ok': False, 'error': error.to_dict()}
    except Exception:
        response = {'ok': False, 'error': HealthError('RUNTIME_UNAVAILABLE', 'Runtime could not be opened; verify paths, dependencies and keys').to_dict()}
    print(json.dumps(document(response), ensure_ascii=False, sort_keys=True))
    result = response.get('result')
    failed = isinstance(result, dict) and result.get('status') in ('failed', 'partial')
    return 0 if response['ok'] and not failed else 1
