#!/usr/bin/env python3
"""Preview or reset selected local Health Weave test state. Stop running clients first."""
import argparse
import fcntl
import os
import stat
from contextlib import contextmanager, closing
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
    markers = (root / 'data/core.sqlite3', root / 'data/providers/oura/auth.sqlite3',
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
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def reject_symlink_parts(path, root):
    cursor = path
    while cursor != root:
        if cursor.is_symlink():
            raise ResetError('Authorization database paths must not contain symbolic links')
        cursor = cursor.parent


def validate_schema(db, prefix):
    rows = db.execute('SELECT version FROM ' + prefix + '.metadata').fetchall()
    if len(rows) != 1 or rows[0][0] != 1:
        raise ResetError('Unsupported database schema; use --all to discard the test runtime')


@contextmanager
def auth_databases(paths, *, readonly):
    core = paths.data / 'core.sqlite3'
    auth = paths.data / 'providers/oura/auth.sqlite3'
    for path in (core, auth):
        reject_symlink_parts(path, paths.root)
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
                validate_schema(db, prefix)
        yield db, core_prefix, auth_prefix


def oura_plan(paths):
    counts = {'applications': 0, 'sessions': 0, 'bindings': 0, 'connections': 0}
    with auth_databases(paths, readonly=True) as (db, core, auth):
        if auth:
            for table in ('applications', 'sessions', 'bindings'):
                counts[table] = db.execute('SELECT count(*) FROM ' + auth + '.' + table).fetchone()[0]
        if core:
            counts['connections'] = db.execute("SELECT count(*) FROM connections WHERE source='oura'").fetchone()[0]
            for table in ('batches', 'source_heads', 'jobs'):
                count = db.execute('SELECT count(*) FROM ' + table + " t JOIN connections c ON c.connection_id=t.connection_id WHERE c.source='oura'").fetchone()[0]
                if count:
                    raise ResetError('Oura has health-processing dependencies; use --all for a complete test reset')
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
        _, external, warnings = output_locations(paths)
        return {'runtime_dir': str(paths.root), 'applied': apply,
                'targets': [t.flag for t in selected],
                'plan': {t.flag: t.preview(paths) for t in selected},
                'external_outputs_preserved': [str(p) for p in sorted(external)], 'warnings': warnings,
                'system_keyring_preserved': True}

    if not apply or not paths.root.exists():
        return prepare()
    with maintenance_lock(paths):
        result = prepare()
        for target in selected:
            target.execute(paths, result['plan'][target.flag])
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog='Default is preview. --apply changes local state; no platform revocation or system-keyring deletion. External output directories and unrelated root files are preserved.')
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
        print(json.dumps({'ok': False, 'error': 'Reset refused or failed; verify the runtime path, schema and dependencies. Stop running clients first. Filesystem cleanup may be partial; rerun after resolving the cause.'}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
