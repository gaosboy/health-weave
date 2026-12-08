"""Oura-private schema and encrypted secret fields; never a health data mirror."""
from contextlib import contextmanager, closing
import json
import os
import sqlite3
from cryptography.fernet import Fernet, InvalidToken
from ....infrastructure.files import private_directory
from ....language.models import HealthError

SCHEMA = '''
CREATE TABLE IF NOT EXISTS metadata(version INTEGER NOT NULL);
INSERT INTO metadata SELECT 1 WHERE NOT EXISTS(SELECT 1 FROM metadata);
CREATE TABLE IF NOT EXISTS applications(
 client_id TEXT PRIMARY KEY, secret BLOB NOT NULL, redirect_uri TEXT NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS bindings(
 account_id TEXT PRIMARY KEY, oura_user_id TEXT NOT NULL UNIQUE,
 connection_id TEXT NOT NULL UNIQUE, client_id TEXT NOT NULL REFERENCES applications,
 tokens BLOB NOT NULL, requested_scopes TEXT NOT NULL, granted_scopes TEXT,
 expires_at REAL NOT NULL, authorized_at REAL NOT NULL, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
 session_id TEXT PRIMARY KEY, actor_account_id TEXT NOT NULL, account_id TEXT NOT NULL,
 client_id TEXT NOT NULL REFERENCES applications, redirect_uri TEXT NOT NULL,
 state_hash TEXT NOT NULL, verifier BLOB, tokens BLOB, created_at REAL NOT NULL,
 expires_at REAL NOT NULL, status TEXT NOT NULL, connection_id TEXT
);
'''


class OuraStore:
    def __init__(self, paths, keys):
        if getattr(keys, 'demo_only', False):
            raise HealthError('REAL_SOURCE_KEYS_REQUIRED', 'Oura requires the system keyring; remove --demo-keys')
        self.path = paths.data / 'providers/oura/auth.sqlite3'
        self.cipher = Fernet(keys.get('oura-auth', create=not self.path.exists()))
        private_directory(self.path.parent)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        self.path.chmod(0o600)
        with self.connect() as db:
            has_metadata = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='metadata'").fetchone()
            if has_metadata and db.execute('SELECT version FROM metadata').fetchone()[0] != 1:
                raise HealthError('SCHEMA_INCOMPATIBLE', 'Unsupported Oura authorization schema')
            db.executescript(SCHEMA)
            db.execute('BEGIN IMMEDIATE')
            # Additive schema-1 migration: issued sessions keep the original endpoint.
            # Existing app credentials can be retried against the current portal.
            for table, default in (('sessions', 'legacy'), ('bindings', 'legacy'), ('applications', 'modern')):
                columns = {r['name'] for r in db.execute('PRAGMA table_info(' + table + ')')}
                if 'authorization_server' not in columns:
                    db.execute('ALTER TABLE ' + table + " ADD COLUMN authorization_server TEXT NOT NULL DEFAULT '" + default + "'")
            session_columns = {r['name'] for r in db.execute('PRAGMA table_info(sessions)')}
            if 'requested_scopes' not in session_columns:
                db.execute("ALTER TABLE sessions ADD COLUMN requested_scopes TEXT NOT NULL DEFAULT 'personal'")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA secure_delete=ON')
            with db:
                yield db

    def encrypt(self, value):
        return self.cipher.encrypt(json.dumps(value).encode())

    def decrypt(self, value):
        try:
            return json.loads(self.cipher.decrypt(value))
        except (InvalidToken, ValueError, TypeError):
            raise HealthError('KEY_UNAVAILABLE', 'Restore the original Oura authorization key') from None
