from contextlib import contextmanager, closing
import os
import sqlite3
from .schema import SCHEMA
from ...infrastructure.files import private_directory
from ...language.models import HealthError


class Repository:
    def __init__(self, paths):
        private_directory(paths.data)
        self.path = paths.data / 'core.sqlite3'
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='metadata'").fetchone():
                versions = [row[0] for row in db.execute('SELECT version FROM metadata')]
                if versions != [2]:
                    raise HealthError('SCHEMA_INCOMPATIBLE', 'Unsupported core schema; clear old health data with the repository reset helper')
            db.executescript(SCHEMA)
        os.chmod(self.path, 0o600)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            with db:
                yield db
