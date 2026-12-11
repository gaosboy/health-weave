"""Encrypted Oura health state, independent from credentials and unified storage.

Only indexing/ownership, hashes, counters, ranges and job metadata are plaintext.
Payloads, upstream identities, cursor values and acquisition context are encrypted.
Callers must hold the runtime write/active-connection guard around mutations;
SQLite also serializes private store transactions. No network I/O occurs here.
"""
from contextlib import contextmanager, closing, nullcontext
from datetime import date, datetime
import hashlib
import json
import os
import sqlite3
import tempfile
from cryptography.fernet import Fernet, InvalidToken
from ....infrastructure.files import private_directory
from ....language.channel import ChannelRevision
from ....language.models import HealthError, instant
from .channel_models import decode_resource, RESOURCE_MODELS

SCHEMA = '''
CREATE TABLE IF NOT EXISTS metadata(version INTEGER NOT NULL);
INSERT INTO metadata SELECT 1 WHERE NOT EXISTS(SELECT 1 FROM metadata);
CREATE TABLE IF NOT EXISTS connections(connection_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, sequence INTEGER NOT NULL DEFAULT 0, purged INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS revisions(revision_id INTEGER PRIMARY KEY AUTOINCREMENT, connection_id TEXT NOT NULL, resource TEXT NOT NULL, identity_hash TEXT NOT NULL, revision INTEGER NOT NULL, payload BLOB NOT NULL, archive_id TEXT NOT NULL, payload_hash TEXT NOT NULL, acquisition_sequence INTEGER NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS pending_revisions ON revisions(connection_id, acknowledged, revision_id);
CREATE TABLE IF NOT EXISTS heads(connection_id TEXT NOT NULL,resource TEXT NOT NULL,identity_hash TEXT NOT NULL,revision_id INTEGER NOT NULL,acquisition_sequence INTEGER NOT NULL, PRIMARY KEY(connection_id,resource,identity_hash));
CREATE TABLE IF NOT EXISTS pages(page_id TEXT PRIMARY KEY,connection_id TEXT NOT NULL,scope_hash TEXT NOT NULL,cursor_hash TEXT NOT NULL,receipt BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS page_cursors ON pages(connection_id,scope_hash,cursor_hash);
CREATE TABLE IF NOT EXISTS page_order(page_id TEXT PRIMARY KEY,page_ordinal INTEGER NOT NULL,acquisition_sequence INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS page_revisions(page_id TEXT NOT NULL,revision_id INTEGER NOT NULL,PRIMARY KEY(page_id,revision_id));
CREATE TABLE IF NOT EXISTS slices(slice_id INTEGER PRIMARY KEY,connection_id TEXT NOT NULL,resource TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,kind TEXT NOT NULL,timezone TEXT NOT NULL,UNIQUE(connection_id,resource,start,end,kind,timezone));
CREATE TABLE IF NOT EXISTS slice_pages(slice_id INTEGER NOT NULL,page_id TEXT NOT NULL,PRIMARY KEY(slice_id,page_id));
CREATE TABLE IF NOT EXISTS conflicts(connection_id TEXT NOT NULL,archive_id TEXT NOT NULL,identity_hash TEXT NOT NULL,PRIMARY KEY(connection_id,archive_id,identity_hash));
'''


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _hash(value):
    return hashlib.sha256(_json(value)).hexdigest()


class OuraChannelStore:
    def __init__(self, paths, archive):
        if getattr(archive.keys, 'demo_only', False):
            raise HealthError('REAL_SOURCE_KEYS_REQUIRED', 'Oura requires the system keyring; remove --demo-keys')
        self.paths, self.archive = paths, archive
        self.path = paths.data / 'providers/oura/health.sqlite3'
        private_directory(self.path.parent)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        self.path.chmod(0o600)
        with self._db() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='metadata'").fetchone():
                if db.execute('SELECT version FROM metadata').fetchone()[0] != 1:
                    raise HealthError('SCHEMA_INCOMPATIBLE', 'Unsupported Oura health schema')
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self, *, write=True):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA secure_delete=ON')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            with db:
                yield db

    def _scope(self, db, connection, *, create=False, allow_purged=False, cleanup=False):
        if connection.source != 'oura' or connection.status not in (('active','purging','purged') if cleanup else ('active',)):
            raise HealthError('CONNECTION_INACTIVE', 'An active Oura connection is required')
        row = db.execute('SELECT * FROM connections WHERE connection_id=?', (connection.connection_id,)).fetchone()
        if row is not None and row['account_id'] != connection.account_id:
            raise HealthError('OWNER_MISMATCH', 'Channel belongs to a different owner')
        if cleanup:
            if row is None:
                db.execute('INSERT INTO connections(connection_id,account_id) VALUES(?,?)', (connection.connection_id,connection.account_id))
            return None
        if row is not None and row['purged']:
            if allow_purged:
                return None
            raise HealthError('CONNECTION_PURGED', 'Connection health data has been purged')
        # Existing state must never trigger generation of a replacement key.
        has_archive = self.archive.has_evidence(connection) if row is None else False
        if row is None and not create and not has_archive:
            return None
        cipher = Fernet(self.archive.keys.get(connection.connection_id, create=create and row is None and not has_archive))
        if row is None and create:
            db.execute('INSERT INTO connections(connection_id,account_id) VALUES(?,?)', (connection.connection_id,connection.account_id))
        return cipher

    @staticmethod
    def _decode(cipher, token):
        try:
            return json.loads(cipher.decrypt(token))
        except (InvalidToken, ValueError, TypeError):
            raise HealthError('CHANNEL_INVALID', 'Channel data fails integrity validation; restore the original key') from None

    def allocate(self, connection):
        with self._db() as db:
            self._scope(db, connection, create=True)
            db.execute('UPDATE connections SET sequence=sequence+1 WHERE connection_id=?', (connection.connection_id,))
            return db.execute('SELECT sequence FROM connections WHERE connection_id=?', (connection.connection_id,)).fetchone()[0]

    @staticmethod
    def _context_scope(context):
        return [context.get(k) for k in ('operation_id','resource','start','end','kind','timezone')]

    def cursor_seen(self, connection, context, cursor):
        with self._db() as db:
            self._scope(db, connection)
            return db.execute('SELECT 1 FROM pages WHERE connection_id=? AND scope_hash=? AND cursor_hash=? LIMIT 1', (connection.connection_id,_hash(self._context_scope(context)),_hash(cursor))).fetchone() is not None

    def ingest(self, connection, batch, *, commit_guard=nullcontext):
        body, context = self.archive.read_evidence(batch, connection)
        return self._ingest_evidence(connection, batch, body, context, commit_guard)

    def _ingest_evidence(self, connection, batch, body, context, commit_guard):
        if not isinstance(context, dict):
            raise HealthError('CHANNEL_CONTEXT_INVALID', 'Archived page has incomplete acquisition context')
        if 'operation_id' not in context and 'operation' in context:
            context['operation_id'] = context['operation']
        required = ('operation_id','resource','start','end','kind','timezone','page_ordinal','acquisition_sequence')
        if not isinstance(context, dict) or any(k not in context for k in required) or context['resource'] not in RESOURCE_MODELS or type(context['acquisition_sequence']) is not int or context['acquisition_sequence'] < 1 or type(context['page_ordinal']) is not int or context['page_ordinal'] < 0:
            raise HealthError('CHANNEL_CONTEXT_INVALID', 'Archived page has incomplete acquisition context')
        # Recovery still authenticates every archive. A committed receipt can
        # then skip business parsing unless its legacy page-order entry is missing.
        with self._db(write=False) as db:
            existing = db.execute('SELECT p.* FROM pages p JOIN page_order o USING(page_id) '
                                  'WHERE p.page_id=?', (batch.archive_id,)).fetchone()
            if existing:
                return self._page_receipt(db, connection, existing)
        try:
            response = json.loads(body, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            records = [response] if context['resource'] == 'personal_info' else response['data']
            token = None if context['resource'] == 'personal_info' else response.get('next_token')
            if not isinstance(records, list) or token is not None and (not isinstance(token, str) or not token):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise HealthError('CHANNEL_INVALID', 'Archived Oura response has an unusable page shape') from None
        models = [decode_resource(context['resource'], value) for value in records]
        prepared = {}
        for model in models:
            upstream_id = model.upstream_id
            identity = _hash(upstream_id)
            fingerprint = _hash(model.payload)
            if identity in prepared and prepared[identity][0] != fingerprint:
                with commit_guard(), self._db() as db:
                    self._scope(db, connection, create=True)
                    db.execute('INSERT OR IGNORE INTO conflicts VALUES(?,?,?)', (connection.connection_id,batch.archive_id,identity))
                raise HealthError('CHANNEL_CONFLICT', 'Oura page contains conflicting records with the same identity')
            if identity not in prepared:
                prepared[identity] = fingerprint, _json({'upstream_id': upstream_id, 'payload': model.payload})
        with commit_guard(), self._db() as db:
            cipher = self._scope(db, connection, create=True)
            existing = db.execute('SELECT * FROM pages WHERE page_id=?', (batch.archive_id,)).fetchone()
            if existing:
                receipt = self._page_receipt(db, connection, existing, cipher=cipher)
                db.execute('INSERT OR IGNORE INTO page_order VALUES(?,?,?)',(batch.archive_id,context['page_ordinal'],context['acquisition_sequence']))
                return receipt
            db.execute('UPDATE connections SET sequence=MAX(sequence,?) WHERE connection_id=?', (context['acquisition_sequence'],connection.connection_id))
            revisions = []
            evidence_revisions = set()
            for identity, (fingerprint, payload) in prepared.items():
                head = db.execute('SELECT r.*,h.acquisition_sequence AS head_sequence FROM heads h JOIN revisions r USING(revision_id) WHERE h.connection_id=? AND h.resource=? AND h.identity_hash=?', (connection.connection_id,context['resource'],identity)).fetchone()
                if head:
                    evidence_revisions.add(head['revision_id'])
                    if context['acquisition_sequence'] < head['head_sequence']:
                        continue
                    if fingerprint == head['payload_hash']:
                        db.execute('UPDATE heads SET acquisition_sequence=? WHERE connection_id=? AND resource=? AND identity_hash=?', (context['acquisition_sequence'],connection.connection_id,context['resource'],identity))
                        continue
                    if context['acquisition_sequence'] == head['head_sequence']:
                        raise HealthError('CHANNEL_CONFLICT', 'Acquisition contains conflicting record revisions')
                revision = head['revision'] + 1 if head else 1
                encrypted = cipher.encrypt(payload)
                row = db.execute('INSERT INTO revisions(connection_id,resource,identity_hash,revision,payload,archive_id,payload_hash,acquisition_sequence) VALUES(?,?,?,?,?,?,?,?)', (connection.connection_id,context['resource'],identity,revision,encrypted,batch.archive_id,fingerprint,context['acquisition_sequence']))
                revision_id = row.lastrowid
                revisions.append(revision_id)
                evidence_revisions.add(revision_id)
                db.execute('INSERT OR REPLACE INTO heads VALUES(?,?,?,?,?)', (connection.connection_id,context['resource'],identity,revision_id,context['acquisition_sequence']))
            page = {'page_id':batch.archive_id,'revision_ids':revisions,'record_count':len(records),'next_token':token}
            receipt = cipher.encrypt(_json({'context':context,'page':page}))
            db.execute('INSERT INTO pages VALUES(?,?,?,?,?)', (batch.archive_id,connection.connection_id,_hash(self._context_scope(context)),_hash(context.get('request_cursor')),receipt))
            db.execute('INSERT INTO page_order VALUES(?,?,?)',(batch.archive_id,context['page_ordinal'],context['acquisition_sequence']))
            db.executemany('INSERT OR IGNORE INTO page_revisions VALUES(?,?)', ((batch.archive_id,r) for r in evidence_revisions))
            return page

    def _page_receipt(self, db, connection, row, *, cipher=None):
        if row['connection_id'] != connection.connection_id:
            raise HealthError('OWNER_MISMATCH', 'Page belongs to a different connection')
        if cipher is None:
            cipher = self._scope(db, connection)
        return self._decode(cipher, row['receipt'])['page']

    def recover_pages(self, connection, commit_guard):
        for evidence in self.archive.scan_evidence(connection):
            if isinstance(evidence, HealthError):
                yield evidence
                continue
            try:
                self._ingest_evidence(connection, *evidence, commit_guard)
            except HealthError as error:
                yield error
        self.reconcile_slices(connection, commit_guard=commit_guard)

    def _revision(self, row, connection, cipher):
        data = self._decode(cipher,row['payload'])
        return ChannelRevision(connection.account_id,connection.connection_id,row['resource'],data['upstream_id'],row['revision_id'],row['revision'],data['payload'],row['archive_id'],row['payload_hash'],row['acquisition_sequence'])

    def pending(self, connection, after=0, limit=100):
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise HealthError('INVALID_LIMIT', 'Channel chunk limit must be between 1 and 1000')
        with self._db() as db:
            cipher = self._scope(db,connection,allow_purged=True)
            return [self._revision(row,connection,cipher) for row in db.execute('SELECT * FROM revisions WHERE connection_id=? AND acknowledged=0 AND revision_id>? ORDER BY revision_id LIMIT ?', (connection.connection_id,after,limit))]

    def get_revision(self, connection, revision_id):
        with self._db() as db:
            cipher = self._scope(db,connection)
            row = db.execute('SELECT * FROM revisions WHERE connection_id=? AND revision_id=?',(connection.connection_id,revision_id)).fetchone()
            if row is None:
                raise HealthError('CHANNEL_REVISION_NOT_FOUND', 'Channel revision does not exist for this connection')
            return self._revision(row,connection,cipher)

    def current(self, connection, *, after=0, limit=1, items=None):
        """Read current source heads in bounded revision-ID order."""
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise HealthError('INVALID_LIMIT', 'Channel chunk limit must be between 1 and 1000')
        filters, args = '', [connection.connection_id, after]
        if items is not None:
            filters = ' AND r.resource IN (' + ','.join('?' for _ in items) + ')'
            args.extend(items)
        with self._db() as db:
            cipher = self._scope(db, connection, allow_purged=True)
            rows = db.execute(
                'SELECT r.* FROM revisions r WHERE r.connection_id=? AND r.revision_id>?'
                + filters + ' AND EXISTS (SELECT 1 FROM heads h WHERE h.connection_id=r.connection_id'
                ' AND h.resource=r.resource AND h.identity_hash=r.identity_hash AND h.revision_id=r.revision_id)'
                ' ORDER BY r.revision_id LIMIT ?', (*args, limit))
            return [self._revision(row, connection, cipher) for row in rows]

    def pending_count(self, connection, resource=None):
        with self._db() as db:
            self._scope(db,connection,allow_purged=True)
            if resource is None:
                return db.execute('SELECT COUNT(*) FROM revisions WHERE connection_id=? AND acknowledged=0', (connection.connection_id,)).fetchone()[0]
            return db.execute('SELECT COUNT(*) FROM revisions WHERE connection_id=? AND resource=? AND acknowledged=0', (connection.connection_id,resource)).fetchone()[0]

    def acknowledge(self, connection, revision_id):
        with self._db() as db:
            self._scope(db,connection)
            if not db.execute('UPDATE revisions SET acknowledged=1 WHERE connection_id=? AND revision_id=?',(connection.connection_id,revision_id)).rowcount:
                raise HealthError('CHANNEL_REVISION_NOT_FOUND', 'Channel revision does not exist for this connection')

    @staticmethod
    def _boundaries(start,end,kind):
        try:
            if kind == 'snapshot':
                return '', ''
            if kind == 'date':
                start,end = date.fromisoformat(start).isoformat(),date.fromisoformat(end).isoformat()
            elif kind == 'time':
                start,end = (datetime.fromisoformat(instant(value).replace('Z','+00:00')).isoformat(timespec='microseconds').replace('+00:00','Z') for value in (start,end))
            elif kind != 'snapshot':
                raise ValueError()
            if end <= start:
                raise ValueError()
            return start,end
        except (ValueError, TypeError):
            raise HealthError('INVALID_RANGE','Channel coverage requires a valid half-open range') from None

    def complete_slice(self, connection, resource, start, end, kind, timezone, page_ids):
        start,end = self._boundaries(start,end,kind)
        with self._db() as db:
            cipher = self._scope(db,connection)
            db.execute('INSERT OR IGNORE INTO slices(connection_id,resource,start,end,kind,timezone) VALUES(?,?,?,?,?,?)',(connection.connection_id,resource,start,end,kind,timezone))
            slice_id = db.execute('SELECT slice_id FROM slices WHERE connection_id=? AND resource=? AND start=? AND end=? AND kind=? AND timezone=?',(connection.connection_id,resource,start,end,kind,timezone)).fetchone()[0]
            previous = None
            operation = None
            count = 0
            for count, page_id in enumerate(page_ids,1):
                row = db.execute('SELECT * FROM pages WHERE page_id=? AND connection_id=?',(page_id,connection.connection_id)).fetchone()
                if row is None:
                    raise HealthError('CHANNEL_INCOMPLETE','Slice references an uncommitted page')
                receipt = self._decode(cipher,row['receipt'])
                context,page = receipt['context'],receipt['page']
                if (context['resource'],*self._boundaries(context['start'],context['end'],context['kind']),context['kind'],context['timezone']) != (resource,start,end,kind,timezone) or context['page_ordinal'] != count-1 or (operation is not None and operation != context['operation_id']) or (count>1 and previous is None) or context.get('request_cursor') != previous:
                    raise HealthError('CHANNEL_INCOMPLETE','Slice page chain does not match archived evidence')
                previous = page['next_token']
                operation = context['operation_id']
                db.execute('INSERT OR IGNORE INTO slice_pages VALUES(?,?)',(slice_id,page_id))
            if count == 0 or previous is not None:
                raise HealthError('CHANNEL_INCOMPLETE','Slice has no verified terminal page')

    def coverage(self, connection, resource, kind, timezone):
        with self._db() as db:
            cipher = self._scope(db,connection,allow_purged=True)
            if kind == 'snapshot':
                return {'floor':None,'collected_through':None,'integrated_through':None}
            # SQLite streams intervals; backlog size does not become Python memory.
            rows = db.execute('SELECT s.*,NOT EXISTS(SELECT 1 FROM slice_pages sp JOIN page_revisions pr USING(page_id) JOIN revisions r USING(revision_id) WHERE sp.slice_id=s.slice_id AND r.acknowledged=0) AS integrated FROM slices s WHERE connection_id=? AND resource=? AND kind=? AND timezone=? ORDER BY start,end',(connection.connection_id,resource,kind,timezone))
            floor=collected=integrated=None
            for row in rows:
                if floor is None:
                    floor=collected=integrated=row['start']
                if row['start'] <= collected:
                    collected=max(collected,row['end'])
                if row['integrated'] and row['start'] <= integrated:
                    integrated=max(integrated,row['end'])
            # An earlier integrated interval cannot bypass newer pending work
            # inside it. Include archived/committed pages from incomplete chains:
            # their changed records already create an integration obligation even
            # though collection has not earned a terminal slice receipt.
            if integrated is not None:
                pending_pages = db.execute('''SELECT p.receipt FROM pages p
                    WHERE p.connection_id=? AND EXISTS(
                        SELECT 1 FROM page_revisions pr JOIN revisions r USING(revision_id)
                        WHERE pr.page_id=p.page_id AND r.acknowledged=0)''',
                    (connection.connection_id,))
                for pending in pending_pages:
                    context = self._decode(cipher,pending['receipt'])['context']
                    if (context['resource'],context['kind'],context['timezone']) == (resource,kind,timezone):
                        pending_start,_ = self._boundaries(context['start'],context['end'],kind)
                        integrated = min(integrated,pending_start)
            return {'floor':floor,'collected_through':collected,'integrated_through':integrated if integrated is not None and integrated > floor else None}

    def reconcile_slices(self, connection, *, commit_guard=nullcontext):
        """Rebuild terminal manifests offline after archive/page-commit interruption.

        Scope iteration and per-chain page IDs stay on disk. Receipt validation is
        identical to normal collection; incomplete or abandoned chains add no range.
        """
        after, completed = '', 0
        while True:
            terminal = None
            with tempfile.TemporaryFile(mode='w+t') as page_ids:
                with self._db(write=False) as db:
                    cipher = self._scope(db,connection)
                    scope = db.execute('SELECT MIN(scope_hash) FROM pages WHERE connection_id=? AND scope_hash>?',(connection.connection_id,after)).fetchone()[0]
                    if scope is None:
                        return completed
                    after = scope
                    # Build reachability on disk in acquisition order. A greedy
                    # newest-root traversal loses an older completed chain when
                    # a later retry stops halfway; choosing the oldest root loses
                    # later successful branches. Every retained node has a proven
                    # chain to ordinal zero, so either branch can complete.
                    db.execute('PRAGMA temp_store=FILE')
                    db.execute('CREATE TEMP TABLE recovery_nodes(page_id TEXT PRIMARY KEY,ordinal INTEGER,sequence INTEGER,next_hash TEXT,parent_id TEXT)')
                    db.execute('CREATE INDEX recovery_edges ON recovery_nodes(ordinal,next_hash,sequence)')
                    rows = db.execute('SELECT p.receipt FROM pages p JOIN page_order o USING(page_id) WHERE p.connection_id=? AND p.scope_hash=? ORDER BY o.acquisition_sequence,o.page_ordinal',(connection.connection_id,scope))
                    terminal_id = None
                    for row in rows:
                        receipt = self._decode(cipher,row['receipt'])
                        context,page = receipt['context'],receipt['page']
                        ordinal,sequence = context['page_ordinal'],context['acquisition_sequence']
                        request_cursor = context.get('request_cursor')
                        parent_id = None
                        if ordinal == 0:
                            if request_cursor is not None:
                                continue
                        else:
                            if request_cursor is None:
                                continue
                            parent = db.execute('SELECT page_id FROM recovery_nodes WHERE ordinal=? AND next_hash=? AND sequence<? ORDER BY sequence DESC LIMIT 1',
                                (ordinal-1,_hash(request_cursor),sequence)).fetchone()
                            if parent is None:
                                continue
                            parent_id = parent['page_id']
                        next_cursor = page['next_token']
                        db.execute('INSERT INTO recovery_nodes VALUES(?,?,?,?,?)',
                            (page['page_id'],ordinal,sequence,_hash(next_cursor) if next_cursor is not None else None,parent_id))
                        if next_cursor is None:
                            terminal,terminal_id = context,page['page_id']
                    if terminal_id is not None:
                        chain = db.execute('''WITH RECURSIVE chain(page_id,ordinal,parent_id) AS (
                            SELECT page_id,ordinal,parent_id FROM recovery_nodes WHERE page_id=?
                            UNION ALL SELECT n.page_id,n.ordinal,n.parent_id FROM recovery_nodes n
                            JOIN chain c ON n.page_id=c.parent_id)
                            SELECT page_id FROM chain ORDER BY ordinal''',(terminal_id,))
                        for row in chain:
                            page_ids.write(row['page_id']+'\n')
                if terminal is not None:
                    page_ids.seek(0)
                    with commit_guard():
                        self.complete_slice(connection,terminal['resource'],terminal['start'],terminal['end'],terminal['kind'],terminal['timezone'],(line.strip() for line in page_ids))
                    completed += 1

    def coverage_entries(self, connection):
        """Report actual acquired window kinds/timezones, without platform payloads."""
        with self._db() as db:
            if self._scope(db, connection, allow_purged=True) is None:
                return []
            scopes = [tuple(row) for row in db.execute(
                'SELECT DISTINCT resource,kind,timezone FROM slices WHERE connection_id=? ORDER BY resource,kind,timezone',
                (connection.connection_id,))]
        return [dict(resource=resource, kind=kind, timezone=zone,
                     **self.coverage(connection, resource, kind, zone),
                     pending_projections=self.pending_count(connection, resource))
                for resource,kind,zone in scopes]

    def purge(self, connection):
        with self._db() as db:
            self._scope(db,connection,cleanup=True)
            db.execute('DELETE FROM slice_pages WHERE slice_id IN(SELECT slice_id FROM slices WHERE connection_id=?)',(connection.connection_id,))
            db.execute('DELETE FROM page_revisions WHERE page_id IN(SELECT page_id FROM pages WHERE connection_id=?)',(connection.connection_id,))
            db.execute('DELETE FROM page_order WHERE page_id IN(SELECT page_id FROM pages WHERE connection_id=?)',(connection.connection_id,))
            for table in ('heads','revisions','pages','slices','conflicts'):
                db.execute('DELETE FROM '+table+' WHERE connection_id=?',(connection.connection_id,))
            db.execute('UPDATE connections SET purged=1 WHERE connection_id=?',(connection.connection_id,))
