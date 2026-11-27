from dataclasses import asdict
import json
import shutil
import sqlite3
import uuid
from ..infrastructure.files import writer_lock
from ..language.health.observation import Observation
from ..language.models import Account, Connection, HealthError, HealthRecord, QueryResult, now


def encode(value):
    return json.dumps(asdict(value) if hasattr(value, '__dataclass_fields__') else value, sort_keys=True, separators=(',', ':'))


class Engine:
    def __init__(self, paths, repository, archive, links, merges):
        self.paths, self.repository, self.archive = paths, repository, archive
        self.links, self.merges = links, merges

    def actor(self, db, context):
        if context is None:
            raise HealthError('CALLER_REQUIRED', 'Select an active calling account')
        row = db.execute('SELECT * FROM accounts WHERE account_id=?', (context.actor_account_id,)).fetchone()
        if not row or row['status'] != 'active':
            raise HealthError('CALLER_INVALID', 'Calling account is unavailable')
        return context.actor_account_id

    def owner(self, db, context, account_id='self'):
        actor = self.actor(db, context)
        owner = actor if account_id in (None, 'self') else account_id
        row = db.execute('SELECT * FROM accounts WHERE account_id=?', (owner,)).fetchone()
        if not row or row['status'] != 'active':
            raise HealthError('ACCOUNT_UNAVAILABLE', 'Target account is unavailable')
        return owner

    def create_account(self, context, display_name):
        if not isinstance(display_name, str) or not display_name.strip():
            raise HealthError('INVALID_ACCOUNT', 'A nonempty display name is required')
        with writer_lock(self.paths), self.repository.connect() as db:
            if db.execute('SELECT count(*) FROM accounts').fetchone()[0]:
                self.actor(db, context)
            account = Account(str(uuid.uuid4()), display_name.strip())
            db.execute('INSERT INTO accounts(account_id,display_name,status) VALUES(?,?,?)', (account.account_id, account.display_name, account.status))
            return account

    def list_accounts(self, context):
        with self.repository.connect() as db:
            self.actor(db, context)
            return [Account(r['account_id'], r['display_name'], r['status']) for r in db.execute('SELECT * FROM accounts ORDER BY rowid')]

    def connect(self, context, source, account_id='self', external_account_ref=None):
        if source not in self.links:
            raise HealthError('SOURCE_UNAVAILABLE', 'Source adapter is not enabled')
        with writer_lock(self.paths):
            with self.repository.connect() as db:
                owner = self.owner(db, context, account_id)
                ref = external_account_ref or source + ':' + owner
                existing = db.execute('SELECT * FROM connections WHERE source=? AND adapter_account_ref=?', (source, ref)).fetchone()
                if existing:
                    if existing['account_id'] != owner or existing['status'] != 'active':
                        raise HealthError('ACCOUNT_ALREADY_BOUND', 'Source account is already bound or unavailable')
                    return Connection(**dict(existing))
                connection = Connection(str(uuid.uuid4()), owner, source, ref, 'pending')
                db.execute('INSERT INTO connections VALUES(?,?,?,?,?)', tuple(asdict(connection).values()))
            # Private authorization and the core database do not share a transaction.
            self.links[source].bind(connection)
            with self.repository.connect() as db:
                db.execute("UPDATE connections SET status='active' WHERE connection_id=?", (connection.connection_id,))
                db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (owner,))
            return Connection(connection.connection_id, owner, source, ref)

    def connections(self, context, account_id='self'):
        with self.repository.connect() as db:
            owner = self.owner(db, context, account_id)
            return [Connection(**dict(r)) for r in db.execute('SELECT * FROM connections WHERE account_id=? ORDER BY rowid', (owner,))]

    def query(self, context, account_id='self', window=None, entity='observation'):
        if entity != 'observation':
            raise HealthError('ENTITY_UNSUPPORTED', 'This iteration supports observation only')
        with self.repository.connect() as db:
            db.execute('BEGIN')
            owner = self.owner(db, context, account_id)
            account = db.execute('SELECT * FROM accounts WHERE account_id=?', (owner,)).fetchone()
            records = []
            for row in db.execute('SELECT * FROM records WHERE account_id=? AND active=1', (owner,)):
                observation = Observation(**json.loads(row['payload_json']))
                if window is None or window.contains(observation.start):
                    records.append(HealthRecord(row['entity_id'], owner, row['revision'], observation, json.loads(row['lineage_json'])))
            records.sort(key=lambda r: (r.payload.start, r.payload.metric_id, r.entity_id))
            pending = db.execute("SELECT count(*) FROM batches WHERE account_id=? AND status!='applied'", (owner,)).fetchone()[0]
            windows = [dict(r) for r in db.execute('SELECT operation_id,start,end,status,error_code,connection_id FROM jobs WHERE account_id=? ORDER BY rowid', (owner,))]
            return QueryResult(owner, account['data_revision'], account['coverage_revision'], tuple(records), {'pending_batches': pending, 'windows': windows, 'scope': 'synthetic observation windows only'})

    def explain(self, context, entity_id, account_id='self'):
        for record in self.query(context, account_id).records:
            if record.entity_id == entity_id:
                return record.provenance
        raise HealthError('RECORD_NOT_FOUND', 'Record is not available for this owner')

    def job(self, context, operation_id):
        with self.repository.connect() as db:
            self.actor(db, context)
            row = db.execute('SELECT * FROM jobs WHERE operation_id=?', (operation_id,)).fetchone()
            if not row:
                raise HealthError('JOB_NOT_FOUND', 'Operation does not exist')
            return dict(row)
