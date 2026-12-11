#!/usr/bin/env python3
"""Preview or reset selected local Health Weave test state. Stop running clients first."""
import argparse
import fcntl
import os
import stat
from contextlib import contextmanager, closing, ExitStack
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Callable
import shutil
import sqlite3
import sys

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY))
from core.config import RuntimePaths
from core.engine.storage.schema import SCHEMA
from core.infrastructure.files import private_directory
from core.language.models import HealthError


class ResetError(Exception):
    pass


def present(path):
    return path.exists() or path.is_symlink()


def validate_root(raw_root):
    raw = Path(raw_root).expanduser()
    if raw.is_symlink():
        raise ResetError('Runtime root must not be a symbolic link')
    root = raw.resolve()
    protected = {Path.home().resolve(), Path('/'), Path('/tmp').resolve(), *REPOSITORY.parents}
    if root in protected or root == REPOSITORY:
        raise ResetError('Refusing to clean a home, repository, or shared system directory')
    if REPOSITORY in root.parents and REPOSITORY / '.runtime' not in (root, *root.parents):
        raise ResetError('Inside the repository only .runtime/ may contain resettable state')
    if (root / 'data').is_symlink():
        raise ResetError('Runtime data directory must not be a symbolic link')
    if (root / 'data/writer.lock').is_symlink():
        raise ResetError('Runtime lock must not be a symbolic link')
    markers = (root / 'data/core.sqlite3', root / 'data/providers/oura/auth.sqlite3', root / 'data/providers/oura/health.sqlite3',
               root / 'data/output-roots.json', root / 'data/writer.lock')
    managed = [root / name for name in ('data', 'output', 'apps')]
    if any(present(p) for p in managed) and not any(present(p) for p in markers):
        raise ResetError('Directory has managed-looking content but no Health Weave runtime marker')
    return RuntimePaths.resolve(root)


@contextmanager
def maintenance_lock(paths):
    """Use Engine's lock inode, with no-follow opening for destructive maintenance."""
    private_directory(paths.data)
    fd = os.open(paths.data / 'writer.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ResetError('Runtime lock must be a single regular file')
        os.fchmod(fd, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ResetError('Runtime is busy; stop clients before resetting') from None
        yield
    finally:
        os.close(fd)


def reject_symlink_parts(path, root):
    cursor = path
    while cursor != root:
        if cursor.is_symlink():
            raise ResetError('Managed data paths must not contain symbolic links')
        cursor = cursor.parent


@contextmanager
def sync_leases(paths):
    directory = paths.data / 'sync-locks'
    reject_symlink_parts(directory, paths.root)
    with ExitStack() as stack:
        for path in sorted(directory.iterdir()) if directory.exists() else ():
            reject_symlink_parts(path, paths.root)
            fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ResetError('Synchronization locks must be single regular files')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ResetError('A synchronization is running; stop clients before resetting') from None
        yield


def validate_database_path(paths, path):
    for candidate in (path, *(Path(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal'))):
        reject_symlink_parts(candidate, paths.root)
        if candidate.exists() and (not candidate.is_file() or candidate.stat().st_nlink != 1):
            raise ResetError('Database files must be single regular files')


@contextmanager
def data_database(paths, relative, *, readonly):
    path = paths.data / relative
    validate_database_path(paths, path)
    if not path.exists():
        yield None
        return
    with closing(sqlite3.connect(path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True, timeout=10)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        validate_schema(db, 'main', versions=(1, 2) if relative == 'core.sqlite3' else (1,))
        yield db


def validate_schema(db, prefix, *, versions=(1,)):
    rows = db.execute('SELECT version FROM ' + prefix + '.metadata').fetchall()
    if len(rows) != 1 or rows[0][0] not in versions:
        raise ResetError('Unsupported database schema; use --all to discard the test runtime')


@contextmanager
def auth_databases(paths, *, readonly):
    core = paths.data / 'core.sqlite3'
    auth = paths.data / 'providers/oura/auth.sqlite3'
    for path in (core, auth):
        validate_database_path(paths, path)
    core_exists, auth_exists = core.exists(), auth.exists()
    if not core_exists and not auth_exists:
        yield None, None, None
        return
    mode = '?mode=ro' if readonly else '?mode=rw'
    main = core if core_exists else auth
    with closing(sqlite3.connect(main.as_uri() + mode, uri=True, timeout=10)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        core_prefix = 'main' if core_exists else None
        auth_prefix = ('oura_auth' if core_exists else 'main') if auth_exists else None
        if core_exists and auth_exists:
            db.execute('ATTACH DATABASE ? AS oura_auth', (auth.as_uri() + mode,))
        for prefix in (core_prefix, auth_prefix):
            if prefix:
                validate_schema(db, prefix, versions=(1, 2) if prefix == core_prefix else (1,))
        yield db, core_prefix, auth_prefix


def oura_plan(paths):
    counts = {'applications': 0, 'sessions': 0, 'bindings': 0, 'connections': 0}
    with auth_databases(paths, readonly=True) as (db, core, auth):
        if auth:
            for table in ('applications', 'sessions', 'bindings'):
                counts[table] = db.execute('SELECT count(*) FROM ' + auth + '.' + table).fetchone()[0]
        if core:
            counts['connections'] = db.execute("SELECT count(*) FROM connections WHERE source='oura'").fetchone()[0]
    return {'counts': counts, 'preserves_accounts': True}


def reset_oura(paths, plan):
    with auth_databases(paths, readonly=False) as (db, core, auth):
        if db is None:
            return
        if auth:
            db.execute('PRAGMA ' + auth + '.secure_delete=ON')
        with db:
            db.execute('BEGIN IMMEDIATE')
            if auth:
                for table in ('bindings', 'sessions', 'applications'):
                    db.execute('DELETE FROM ' + auth + '.' + table)
            if core:
                db.execute("UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id IN (SELECT account_id FROM connections WHERE source='oura')")
                db.execute("DELETE FROM connections WHERE source='oura'")
        if auth:
            db.execute('VACUUM ' + auth)


LEGACY_CHANNEL_TABLES = ('channel_projections', 'channel_projected_heads', 'channel_projection_receipts')
CHANNEL_TABLES = ('channel_records', 'channel_integration_receipts')
COMMON_HEALTH_TABLES = ('unified_records', 'source_heads', 'batches', 'records', 'jobs')
UNIFIED_TABLES = (*COMMON_HEALTH_TABLES, *CHANNEL_TABLES)
OURA_CHANNEL_TABLES = ('connections', 'revisions', 'heads', 'pages', 'page_order',
                       'page_revisions', 'slices', 'slice_pages', 'conflicts')


def oura_dependencies(paths):
    counts = {}
    with data_database(paths, 'core.sqlite3', readonly=True) as db:
        if db:
            version = db.execute('SELECT version FROM metadata').fetchone()[0]
            references = CHANNEL_TABLES if version == 2 else LEGACY_CHANNEL_TABLES
            for table in (*references, 'source_heads', 'batches', 'jobs'):
                counts[table] = db.execute('SELECT count(*) FROM ' + table +
                    " WHERE connection_id IN (SELECT connection_id FROM connections WHERE source='oura')").fetchone()[0]
    return counts


def oura_data_paths(paths):
    database = paths.data / 'providers/oura/health.sqlite3'
    return [paths.data / 'archive/oura', database,
            *(Path(str(database) + suffix) for suffix in ('-wal', '-shm', '-journal'))]


def validate_dependencies(paths, selected):
    if 'unified-data' in selected and 'oura-data' not in selected:
        with data_database(paths, 'core.sqlite3', readonly=True) as db:
            if db and db.execute('SELECT version FROM metadata').fetchone()[0] == 1:
                raise ResetError('Old core schema requires --unified-data and --oura-data together')
    if not selected.intersection(('oura-data', 'oura-auth')):
        return
    dependencies = oura_dependencies(paths)
    if any(count for table, count in dependencies.items() if table != 'jobs') and 'unified-data' not in selected:
        raise ResetError('Oura data has unified references; also select --unified-data (and --oura-data when clearing authorization)')
    if 'oura-auth' in selected and 'oura-data' not in selected:
        if any(present(path) for path in oura_data_paths(paths)) or dependencies.get('jobs'):
            raise ResetError('Oura authorization has channel/archive dependencies; also select --oura-data')


def oura_data_plan(paths):
    archive = paths.data / 'archive/oura'
    # The final archive entry may be a symlink to unlink, never traverse its parents.
    reject_symlink_parts(archive.parent, paths.root)
    counts = {table: 0 for table in OURA_CHANNEL_TABLES}
    with data_database(paths, 'providers/oura/health.sqlite3', readonly=True) as db:
        if db:
            for table in counts:
                counts[table] = db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
    return {'paths': [str(path) for path in oura_data_paths(paths) if present(path)], 'counts': counts,
            'oura_jobs': oura_dependencies(paths).get('jobs', 0), 'preserves_accounts': True,
            'preserves_authorization': True, 'preserves_other_source_archives': True}


def reset_oura_data(paths, plan):
    with data_database(paths, 'core.sqlite3', readonly=False) as db:
        if db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                db.execute("DELETE FROM jobs WHERE connection_id IN (SELECT connection_id FROM connections WHERE source='oura')")
                db.execute("UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id IN (SELECT account_id FROM connections WHERE source='oura')")
    remove_paths(paths, plan)


def unified_plan(paths):
    counts = {table: 0 for table in UNIFIED_TABLES}
    version = None
    with data_database(paths, 'core.sqlite3', readonly=True) as db:
        if db:
            version = db.execute('SELECT version FROM metadata').fetchone()[0]
            if version == 1:
                counts = {table: 0 for table in (*COMMON_HEALTH_TABLES, *LEGACY_CHANNEL_TABLES)}
            for table in counts:
                counts[table] = db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
    # Oura is the only implemented private channel store. Never strand unknown outboxes.
    providers = paths.data / 'providers'
    reject_symlink_parts(providers, paths.root)
    if providers.exists() and any(p.name != 'oura' and present(p / 'health.sqlite3') for p in providers.iterdir()):
        raise ResetError('Unified reset cannot reset an unknown channel outbox; use a supported runtime or --all')
    revisions = acknowledged = 0
    with data_database(paths, 'providers/oura/health.sqlite3', readonly=True) as db:
        if db:
            revisions = db.execute('SELECT count(*) FROM revisions').fetchone()[0]
            acknowledged = db.execute('SELECT count(*) FROM revisions WHERE acknowledged!=0').fetchone()[0]
    return {'counts': counts, 'core_schema': version, 'oura_revisions_retained': revisions,
            'oura_acknowledgements_to_reset': acknowledged,
            'preserves_accounts': True, 'preserves_authorization': True,
            'preserves_channel_payloads_and_archives': True, 'preserves_policies_and_outputs': True}


def reset_unified(paths, plan):
    # Requeue first, then clear core in a separate transaction: cross-file WAL
    # commits are not assumed atomic. An interrupted core clear remains replay-safe.
    with data_database(paths, 'providers/oura/health.sqlite3', readonly=False) as db:
        if db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('UPDATE revisions SET acknowledged=0 WHERE acknowledged!=0')
    with data_database(paths, 'core.sqlite3', readonly=False) as db:
        if db:
            db.execute('PRAGMA secure_delete=ON')
            with db:
                db.execute('BEGIN IMMEDIATE')
                for table in COMMON_HEALTH_TABLES:
                    db.execute('DELETE FROM ' + table)
                if plan['core_schema'] == 1:
                    # This explicit reset discards old health tables without translating rows.
                    for table in ('unified_records', *LEGACY_CHANNEL_TABLES):
                        db.execute('DROP TABLE ' + table)
                    db.execute('UPDATE metadata SET version=2')
                    for statement in SCHEMA.split(';'):
                        if statement.strip():
                            db.execute(statement)
                else:
                    for table in CHANNEL_TABLES:
                        db.execute('DELETE FROM ' + table)
                db.execute('UPDATE accounts SET data_revision=data_revision+1,coverage_revision=coverage_revision+1')
            if plan['core_schema'] == 1:
                db.execute('VACUUM')


def output_locations(paths):
    internal, external, warnings = {paths.root / 'output'}, set(), []
    index = paths.data / 'output-roots.json'
    if not present(index):
        return internal, external, warnings
    try:
        reject_symlink_parts(index, paths.root)
        entries = json.loads(index.read_text())
        if not isinstance(entries, list) or any(not isinstance(p, str) for p in entries):
            raise ValueError()
        for entry in entries:
            output = RuntimePaths.resolve(paths.root, output_dir=entry).output
            if paths.root in output.parents:
                internal.add(output)
            else:
                external.add(output)
    except (ResetError, OSError, ValueError, HealthError):
        warnings.append('Output index could not be fully inspected; unrecognized output locations are preserved')
    return internal, external, warnings


def outputs_plan(paths):
    internal, _, _ = output_locations(paths)
    return {'paths': [str(p) for p in sorted(internal) if present(p)]}


def all_plan(paths):
    entries = sorted(paths.data.iterdir()) if paths.data.exists() else []
    paths_to_remove = [p for p in entries if p.name != 'writer.lock']
    paths_to_remove += [Path(p) for p in outputs_plan(paths)['paths']]
    if present(paths.root / 'apps'):
        paths_to_remove.append(paths.root / 'apps')
    return {'paths': [str(p) for p in sorted(set(paths_to_remove))], 'preserves_accounts': False}


def remove_paths(paths, plan):
    # The plan contains direct managed children, never paths from runtime metadata.
    for entry in plan['paths']:
        path = Path(entry)
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()


@dataclass(frozen=True)
class CleanupTarget:
    flag: str
    description: str
    preview: Callable[[RuntimePaths], dict]
    execute: Callable[[RuntimePaths, dict], None]


# Add a target here and regression tests when another kind of state needs reset.
# No discovery/plugins, arbitrary path deletion, or shell command execution.
TARGETS = (
    CleanupTarget('unified-data', 'Clear unified health data, associations, receipts and jobs; requeue retained Oura revisions; keep Accounts and authorization', unified_plan, reset_unified),
    CleanupTarget('oura-data', 'Clear Oura channel database, raw archives and sync jobs; keep Accounts and authorization', oura_data_plan, reset_oura_data),
    CleanupTarget('oura-auth', 'Clear Oura application credentials, sessions, bindings and connections; keep Accounts', oura_plan, reset_oura),
    CleanupTarget('outputs', 'Remove registered output directories inside this runtime; keep data and external outputs', outputs_plan, remove_paths),
    CleanupTarget('all', 'Remove runtime data, output/ and apps/; Accounts return to uninitialized state', all_plan, remove_paths),
)



def reset(runtime_dir, targets, *, apply=False):
    paths = validate_root(runtime_dir)
    selected = [t for t in TARGETS if t.flag in targets]
    if not selected or len(selected) != len(set(targets)):
        raise ResetError('Select a known cleanup target')
    if 'all' in targets and len(selected) != 1:
        raise ResetError('--all cannot be combined with other cleanup targets')

    def prepare():
        # Revalidate after acquiring the lock; preflight every target before mutation.
        validate_root(runtime_dir)
        validate_dependencies(paths, set(targets))
        _, external, warnings = output_locations(paths)
        return {'runtime_dir': str(paths.root), 'applied': apply,
                'targets': [t.flag for t in selected],
                'plan': {t.flag: t.preview(paths) for t in selected},
                'external_outputs_preserved': [str(p) for p in sorted(external)], 'warnings': warnings,
                'system_keyring_preserved': True}

    if not apply or not paths.root.exists():
        return prepare()
    with maintenance_lock(paths), sync_leases(paths):
        result = prepare()
        for target in selected:
            target.execute(paths, result['plan'][target.flag])
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog='Default is preview. --apply changes local state across all Accounts in the selected runtime; no platform revocation or system-keyring deletion. External output directories and unrelated root files are preserved.')
    parser.add_argument('--runtime-dir', type=Path, default=Path.home() / '.health-weave/record')
    parser.add_argument('--apply', action='store_true', help='Execute the selected cleanup; otherwise only preview')
    for target in TARGETS:
        parser.add_argument('--' + target.flag, action='store_true', help=target.description)
    args = parser.parse_args(argv)
    targets = [t.flag for t in TARGETS if getattr(args, t.flag.replace('-', '_'))]
    if not targets:
        parser.error('Select ' + ', '.join('--' + t.flag for t in TARGETS))
    try:
        result = reset(args.runtime_dir, targets, apply=args.apply)
    except ResetError as error:
        print(json.dumps({'ok': False, 'error': str(error)}))
        return 1
    except (OSError, sqlite3.Error, HealthError):
        # No database rows, paths from exceptions, credentials or raw payloads logged.
        print(json.dumps({'ok': False, 'error': 'Reset refused or failed; verify the runtime path, schema and dependencies. Stop running clients first. Cleanup may be partial; rerun the same targets after resolving the cause.'}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
