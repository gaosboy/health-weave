"""Caller-bound receiver callbacks. Link owns transport and the private pairing."""
from dataclasses import asdict

from ..infrastructure.files import writer_lock
from ..language.models import Connection, HealthError
from .channel_sync import ChannelSyncService


class Receiver:
    def __init__(self, engine, context, source):
        self.engine, self.context = engine, context
        if source not in engine.links or not engine.links[source].describe().get('push'):
            raise HealthError('SOURCE_UNAVAILABLE', 'Select an enabled push source')
        self.link = engine.links[source]
        self.identifiers = engine.integrators[source].identifiers

    def serve(self, **options):
        self.accounts()
        return self.link.serve(self, **options)

    def accounts(self):
        return [asdict(a) for a in self.engine.list_accounts(self.context) if a.status == 'active']

    def pair(self, owner, *credential):
        with writer_lock(self.engine.paths), self.engine.repository.connect() as db:
            if self.engine.owner(db, self.context, owner) != owner:
                raise HealthError('ACCOUNT_SCOPE', 'Explicit owner required')
            conn = self.link.channel_store().pair(owner, *credential)
            row = db.execute('SELECT * FROM connections WHERE connection_id=?', (conn.connection_id,)).fetchone()
            if row:
                if Connection(**dict(row)) != conn:
                    raise HealthError('ACCOUNT_SCOPE', 'Connection unavailable')
                return conn, False
            db.execute('INSERT INTO connections VALUES(?,?,?,?,?)', tuple(asdict(conn).values()))
            db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (owner,))
            return conn, True

    def authorize(self, conn):
        if conn not in self.engine.connections(self.context, conn.account_id):
            raise HealthError('ACCOUNT_SCOPE', 'Connection unavailable')
        self.link.check_binding(conn)

    def receive(self, conn, stream, ordinal=None, raw=None, abandon=False):
        sync = ChannelSyncService(self.engine, self.context)
        store = self.link.channel_store()
        with sync.lease(conn):
            with sync.guard(conn):
                if ordinal is None:
                    return store.receipt(conn, stream, abandon=abandon)
                batch = store.acquire(conn, stream, ordinal, raw)
            with sync.guard(conn):
                duplicate = store.ingest(conn, batch)
                if not duplicate:
                    with self.engine.repository.connect() as db:
                        db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?',
                                   (conn.account_id,))
            accepted = store.receipt(conn, stream, ordinal, duplicate)
            if duplicate or accepted[1]['page']['integration']['pending_revisions'] == 0:
                return accepted
            try:
                sync.drain(conn, page_id=batch.archive_id)
                return store.receipt(conn, stream, ordinal)
            except Exception:
                # The page already committed. The client can re-read it after repair.
                return accepted
