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
            db.executescript(SCHEMA)
            if db.execute('SELECT version FROM metadata').fetchone()[0] != 1:
                raise HealthError('SCHEMA_INCOMPATIBLE', 'Unsupported database schema')
        os.chmod(self.path, 0o600)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            with db:
                yield db
