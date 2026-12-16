from dataclasses import asdict
import json
import uuid
from ..infrastructure.files import writer_lock
from ..language.health.observation import Observation
from ..language.models import Account, Connection, HealthError, HealthRecord, QueryResult


def encode(value):
    return json.dumps(asdict(value) if hasattr(value, '__dataclass_fields__') else value, sort_keys=True, separators=(',', ':'))


class Engine:
    def __init__(self, paths, repository, archive, links, merges, integrators):
        self.paths, self.repository, self.archive = paths, repository, archive
        self.links, self.merges = links, merges
        self.integrators = integrators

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

    def default_account(self):
        with self.repository.connect() as db:
            row = db.execute("SELECT a.* FROM accounts a JOIN account_defaults d ON a.account_id=d.account_id WHERE d.singleton=1 AND a.status='active'").fetchone()
            return Account(row['account_id'], row['display_name'], row['status']) if row else None

    def initialization_options(self):
        # Local setup discovery only; does not establish a request identity.
        with self.repository.connect() as db:
            return [Account(r['account_id'], r['display_name'], r['status']) for r in db.execute("SELECT * FROM accounts WHERE status='active' ORDER BY rowid")]

    def initialize_account(self, default_account_id=None):
        with writer_lock(self.paths), self.repository.connect() as db:
            current = db.execute('SELECT account_id FROM account_defaults WHERE singleton=1').fetchone()
            if current:
                selected = current['account_id']
                if default_account_id is not None and default_account_id != selected:
                    raise HealthError('DEFAULT_ACCOUNT_EXISTS', 'The default caller is already configured; use --actor to select another caller')
            elif default_account_id is not None:
                selected = default_account_id
            elif db.execute('SELECT count(*) FROM accounts').fetchone()[0]:
                raise HealthError('DEFAULT_ACCOUNT_REQUIRED', 'Select an existing Account as the default caller')
            else:
                selected = str(uuid.uuid4())
                db.execute("INSERT INTO accounts(account_id,display_name,status) VALUES(?,?,'active')", (selected, 'Primary user'))
            row = db.execute("SELECT * FROM accounts WHERE account_id=? AND status='active'", (selected,)).fetchone()
            if not row:
                raise HealthError('ACCOUNT_UNAVAILABLE', 'Default Account must be active')
            db.execute('INSERT OR IGNORE INTO account_defaults VALUES(1,?)', (selected,))
            return Account(row['account_id'], row['display_name'], row['status'])

    def _authorization_link(self, source):
        link = self.links.get(source)
        if link is None or not link.describe().get('oauth'):
            raise HealthError('AUTHORIZATION_UNSUPPORTED', 'Source does not support authorization')
        return link

    def authorization_applications(self, context, source):
        with writer_lock(self.paths), self.repository.connect() as db:
            self.actor(db, context)
            link = self._authorization_link(source)
            if not callable(getattr(link, 'applications', None)):
                raise HealthError('AUTHORIZATION_UNSUPPORTED', 'Source does not list saved applications')
            return link.applications()

    def authorization_diagnose_application(self, context, source, client_id):
        with writer_lock(self.paths), self.repository.connect() as db:
            self.actor(db, context)
            link = self._authorization_link(source)
            if not callable(getattr(link, 'diagnose_application', None)):
                raise HealthError('AUTHORIZATION_UNSUPPORTED', 'Source does not support application authentication diagnostics')
            return link.diagnose_application(client_id)

    def authorization_application_secret_matches(self, context, source, client_id, client_secret):
        with writer_lock(self.paths), self.repository.connect() as db:
            self.actor(db, context)
            link = self._authorization_link(source)
            return link.application_secret_matches(client_id, client_secret)

    def authorization_prepare(self, context, source, account_id='self', **application):
        with writer_lock(self.paths), self.repository.connect() as db:
            owner = self.owner(db, context, account_id)
            return self._authorization_link(source).prepare(context.actor_account_id, owner, **application)

    def _confirm_authorization(self, db, connection):
        from dataclasses import asdict
        existing = db.execute('SELECT * FROM connections WHERE source=? AND adapter_account_ref=?',
                              (connection.source, connection.adapter_account_ref)).fetchone()
        if existing and (existing['connection_id'] != connection.connection_id or existing['account_id'] != connection.account_id or existing['status'] not in ('active', 'pending')):
            raise HealthError('ACCOUNT_ALREADY_BOUND', 'Core connection is bound or unavailable; ownership was not changed')
        db.execute('INSERT OR IGNORE INTO connections VALUES(?,?,?,?,?)', tuple(asdict(connection).values()))
        db.execute("UPDATE connections SET status='active' WHERE connection_id=?", (connection.connection_id,))
        if not existing or existing['status'] != 'active':
            db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (connection.account_id,))

    def authorization_complete(self, context, source, session_id, account_id='self', **callback):
        with writer_lock(self.paths):
            with self.repository.connect() as db:
                owner = self.owner(db, context, account_id)
            link = self._authorization_link(source)
            connection = link.complete(context.actor_account_id, owner, session_id, **callback)
            with self.repository.connect() as db:
                self._confirm_authorization(db, connection)
            link.confirm(connection)
            return connection

    def authorization_recover(self, context, source, account_id='self'):
        with writer_lock(self.paths):
            with self.repository.connect() as db:
                owner = self.owner(db, context, account_id)
            link = self._authorization_link(source)
            connections, errors = [], []
            for item in link.recover(context.actor_account_id, owner):
                if 'error' in item:
                    errors.append(item['error'])
                    continue
                connection = item['connection']
                try:
                    with self.repository.connect() as db:
                        self._confirm_authorization(db, connection)
                    link.confirm(connection)
                    connections.append(connection)
                except HealthError as error:
                    errors.append(error.to_dict())
            status = 'partial' if errors and connections else ('failed' if errors else 'succeeded')
            return {'status': status, 'connections': connections, 'errors': errors}

    def authorization_cancel(self, context, source, session_id, account_id='self'):
        with writer_lock(self.paths), self.repository.connect() as db:
            owner = self.owner(db, context, account_id)
            self._authorization_link(source).cancel(context.actor_account_id, owner, session_id)

    def authorization_status(self, context, source, account_id='self'):
        with self.repository.connect() as db:
            owner = self.owner(db, context, account_id)
            return self._authorization_link(source).status(owner)

    def connect(self, context, source, account_id='self', external_account_ref=None):
        if source not in self.links:
            raise HealthError('SOURCE_UNAVAILABLE', 'Source adapter is not enabled')
        if self.links[source].describe().get('push'):
            raise HealthError('PAIRING_REQUIRED', 'Use the push receiver to pair this source')
        if self.links[source].describe().get('oauth'):
            raise HealthError('AUTHORIZATION_REQUIRED', 'Use the source interactive authorization flow before creating its connection')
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
            raise HealthError('ENTITY_UNSUPPORTED', 'Only observation entities are supported')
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
        with self.repository.connect() as db:
            owner = self.owner(db, context, account_id)
            row = db.execute('SELECT lineage_json,field_states_json FROM unified_records WHERE entity_id=? AND account_id=? AND active=1', (entity_id, owner)).fetchone()
            if row:
                return {**json.loads(row['lineage_json']), 'field_states': json.loads(row['field_states_json'])}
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
