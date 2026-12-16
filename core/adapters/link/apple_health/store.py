"""Connection-scoped channel journal. Each page transaction includes all work edges."""
import base64
from contextlib import closing, contextmanager
from hashlib import sha256
import os
import re
import sqlite3
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken

from ....infrastructure.files import private_directory
from ....language.channel import ChannelRevision
from ....language.models import Connection, HealthError, instant
from .protocol import LIMITS, Rejection, canonical, decode, identity, validate

SCHEMA = """
CREATE TABLE IF NOT EXISTS bindings(
 connection_id TEXT PRIMARY KEY, account_id TEXT UNIQUE NOT NULL, ref TEXT NOT NULL,
 proof BLOB NOT NULL, active INTEGER DEFAULT 1, purged INTEGER DEFAULT 0,
 sequence INTEGER DEFAULT 0, last_page TEXT);
CREATE TABLE IF NOT EXISTS streams(
 connection_id TEXT REFERENCES bindings ON DELETE CASCADE, stream TEXT, resource TEXT,
 scope BLOB, state TEXT, ordinal INTEGER, PRIMARY KEY(connection_id,stream));
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON streams(connection_id) WHERE state='open';
CREATE TABLE IF NOT EXISTS pages(
 connection_id TEXT, stream TEXT, ordinal INTEGER, page_id TEXT, digest TEXT, accepted INTEGER,
 created INTEGER, waiting INTEGER, PRIMARY KEY(connection_id,stream,ordinal), UNIQUE(connection_id,page_id),
 FOREIGN KEY(connection_id,stream) REFERENCES streams ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS parts(
 connection_id TEXT, stream TEXT, idx INTEGER, total INTEGER, digest TEXT, size INTEGER, chunk BLOB,
 PRIMARY KEY(connection_id,stream,idx), FOREIGN KEY(connection_id,stream) REFERENCES streams ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS revisions(
 revision_id INTEGER PRIMARY KEY AUTOINCREMENT, connection_id TEXT REFERENCES bindings ON DELETE CASCADE,
 resource TEXT, key_hash TEXT, revision INTEGER, payload BLOB, archive_id TEXT, payload_hash TEXT,
 sequence INTEGER, acknowledged INTEGER DEFAULT 0, UNIQUE(connection_id,revision_id));
CREATE INDEX IF NOT EXISTS pending ON revisions(connection_id,acknowledged,revision_id);
CREATE TABLE IF NOT EXISTS heads(
 connection_id TEXT, resource TEXT, key_hash TEXT, revision_id INTEGER,
 PRIMARY KEY(connection_id,resource,key_hash),
 FOREIGN KEY(connection_id,revision_id) REFERENCES revisions(connection_id,revision_id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS page_revisions(
 connection_id TEXT NOT NULL, page_id TEXT NOT NULL, revision_id INTEGER NOT NULL,
 PRIMARY KEY(connection_id,page_id,revision_id),
 FOREIGN KEY(connection_id,page_id) REFERENCES pages(connection_id,page_id) ON DELETE CASCADE,
 FOREIGN KEY(connection_id,revision_id) REFERENCES revisions(connection_id,revision_id) ON DELETE CASCADE);
PRAGMA user_version=1;
"""


def status(waiting, pending):
    return 'waiting_for_parts' if waiting else 'pending' if pending else 'complete'


class Store:
    def __init__(self, paths, archive):
        if getattr(archive.keys, 'demo_only', False):
            raise HealthError('REAL_SOURCE_KEYS_REQUIRED', 'Apple Health requires system keys')
        self.archive = archive
        self.path = paths.data / 'providers/apple_health/health.sqlite3'
        private_directory(self.path.parent)
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        self.authorization = self.path.with_name('pairing.sqlite3')
        os.close(os.open(self.authorization, os.O_CREAT | os.O_RDWR, 0o600))
        with self.db(pairing=True) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS pairing.identities(
                connection_id TEXT PRIMARY KEY, identity_hash TEXT UNIQUE NOT NULL, identity BLOB NOT NULL)''')
            if db.execute('PRAGMA user_version').fetchone()[0] not in (0, 1):
                raise HealthError('SCHEMA_INCOMPATIBLE', 'Unsupported Apple Health schema')
            db.executescript(SCHEMA)

    @contextmanager
    def db(self, conn=None, write=False, pairing=False):
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.row_factory = sqlite3.Row
                if pairing:
                    db.execute('ATTACH DATABASE ? AS pairing', (str(self.authorization),))
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('PRAGMA secure_delete=ON')
                db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                if conn is None:
                    yield db
                    return
                row = db.execute('SELECT * FROM bindings WHERE connection_id=? AND account_id=? AND ref=? AND active=1 AND purged=0',
                                 (conn.connection_id, conn.account_id, conn.adapter_account_ref)).fetchone()
                if not row or conn.source != 'apple_health' or conn.status != 'active':
                    raise HealthError('ACCOUNT_SCOPE', 'Binding unavailable')
                cipher = Fernet(self.archive.keys.get(conn.connection_id))
                if cipher.decrypt(row['proof']) != canonical([conn.account_id, conn.adapter_account_ref]):
                    raise InvalidToken()
                yield db, cipher
        except InvalidToken:
            raise HealthError('KEY_UNAVAILABLE', 'Restore original channel keys', retryable=True) from None
        except sqlite3.Error:
            raise HealthError('STORAGE_UNAVAILABLE', 'Channel database unavailable', retryable=True) from None

    def pair(self, owner, namespace, user):
        raw = canonical([namespace, user])
        digest = sha256(raw).hexdigest()
        with self.db(write=True, pairing=True) as db:
            existing = db.execute('''SELECT * FROM bindings LEFT JOIN pairing.identities USING(connection_id)
                                   WHERE identity_hash=? OR account_id=?''',
                                  (digest, owner)).fetchone()
            if existing:
                if existing['identity_hash'] != digest or existing['account_id'] != owner:
                    raise Rejection(409, 'BINDING_CONFLICT')
                conn = Connection(existing['connection_id'], owner, 'apple_health', existing['ref'])
                if not existing['active'] or existing['purged']:
                    raise Rejection(403, 'ACCOUNT_SCOPE')
                if Fernet(self.archive.keys.get(conn.connection_id)).decrypt(existing['identity']) != raw:
                    raise Rejection(409, 'BINDING_CONFLICT')
                return conn
            cid, ref = str(uuid4()), str(uuid4())
            cipher = Fernet(self.archive.keys.get(cid, create=True))
            db.execute('INSERT INTO pairing.identities VALUES(?,?,?)', (cid, digest, cipher.encrypt(raw)))
            db.execute('INSERT INTO bindings(connection_id,account_id,ref,proof) VALUES(?,?,?,?)',
                       (cid, owner, ref, cipher.encrypt(canonical([owner, ref]))))
            return Connection(cid, owner, 'apple_health', ref)

    def purge(self, conn):
        with self.db(write=True) as db:
            if not db.execute('''UPDATE bindings SET active=0,purged=1,last_page=NULL,sequence=0
                    WHERE connection_id=? AND account_id=? AND ref=?''',
                    (conn.connection_id, conn.account_id, conn.adapter_account_ref)).rowcount:
                raise HealthError('ACCOUNT_SCOPE', 'Unknown binding')
            for table in ('streams', 'revisions'):
                db.execute('DELETE FROM ' + table + ' WHERE connection_id=?', (conn.connection_id,))

    def _purged(self, conn):
        with self.db() as db:
            return db.execute('SELECT 1 FROM bindings WHERE connection_id=? AND account_id=? AND purged=1',
                              (conn.connection_id, conn.account_id)).fetchone()

    def acquire(self, conn, stream, ordinal, raw):
        cid = conn.connection_id
        with self.db(conn, True) as (db, _):
            db.execute('UPDATE bindings SET sequence=sequence+1 WHERE connection_id=?', (cid,))
            sequence, previous = db.execute('SELECT sequence,last_page FROM bindings WHERE connection_id=?',
                                            (cid,)).fetchone()
            current = db.execute("SELECT stream,ordinal FROM streams WHERE connection_id=? AND state='open'",
                                 (cid,)).fetchone()
            eligible = (tuple(current) == (stream, ordinal) if current else
                        ordinal == 0 and not db.execute('SELECT 1 FROM streams WHERE connection_id=? AND stream=?',
                                                        (cid, stream)).fetchone())
        context = dict(stream=stream, ordinal=ordinal, acquisition_sequence=sequence, predecessor=previous,
                       next_ordinal=current['ordinal'] if current else 0, eligible=eligible)
        return self.archive.write(conn, raw, context)

    def recover_pages(self, conn, guard):
        with self.db(conn):
            pass
        candidates = []
        for item in self.archive.scan_evidence(conn):
            if isinstance(item, HealthError):
                yield item
            elif item[2]['eligible']:
                candidates.append((item[2]['acquisition_sequence'], item[0]))
        for _, batch in sorted(candidates):
            try:
                with guard():
                    self.ingest(conn, batch)
            except Rejection:
                continue  # Invalid JSON, abandoned streams and obsolete positions stay quarantined.
            except HealthError as exc:
                yield exc

    def ingest(self, conn, batch):
        raw, ctx = self.archive.read_evidence(batch, conn)
        cid, stream, ordinal = conn.connection_id, ctx['stream'], ctx['ordinal']
        key = (cid, stream)
        with self.db(conn, True) as (db, cipher):
            prior = db.execute('SELECT digest FROM pages WHERE connection_id=? AND stream=? AND ordinal=?',
                               (*key, ordinal)).fetchone()
            if prior:
                if prior[0] != batch.payload_hash:
                    raise Rejection(409, 'PAGE_CONFLICT')
                return True
            row = db.execute('SELECT * FROM streams WHERE connection_id=? AND stream=?', key).fetchone()
            if row and row['state'] != 'open':
                raise Rejection(409, 'STREAM_CLOSED')
            if not row and db.execute("SELECT 1 FROM streams WHERE connection_id=? AND state='open'", (cid,)).fetchone():
                raise Rejection(409, 'STREAM_ACTIVE')
            previous = db.execute('SELECT last_page FROM bindings WHERE connection_id=?', (cid,)).fetchone()[0]
            if (not ctx['eligible'] or previous != ctx['predecessor'] or
                    ordinal != (row['ordinal'] if row else 0)):
                raise Rejection(409, 'PAGE_OUT_OF_ORDER')
            page = decode(raw)
            resource = validate(page)
            scope = canonical([page['resource'], page['selection']])
            if row and cipher.decrypt(row['scope']) != scope:
                raise Rejection(409, 'PAGE_CONFLICT')
            if not row:
                db.execute("INSERT INTO streams VALUES(?,?,?,?,'open',0)", (*key, resource, cipher.encrypt(scope)))
            records = self._records(db, cipher, key, page)
            seen, links, created = {}, [], 0
            for record in records or ():
                upstream = identity(record, page)
                payload = canonical(record)
                digest = sha256(payload).hexdigest()
                if upstream in seen:
                    if seen[upstream] != digest:
                        raise Rejection(422, 'INVALID_RECORD')
                    continue
                seen[upstream] = digest
                index = (cid, resource, sha256(upstream.encode()).hexdigest())
                head = db.execute('''SELECT revision_id,revision,payload_hash FROM heads JOIN revisions
                    USING(connection_id,revision_id,resource,key_hash) WHERE connection_id=? AND resource=?
                    AND key_hash=?''', index).fetchone()
                # A fresh stream cannot restore a deleted UUID. Link its receipt
                # to the tombstone, including any outstanding withdrawal work.
                reuse_head = head and head['payload_hash'] == digest
                if (head and not reuse_head and record['operation'] == 'upsert'
                        and page['resource']['kind'] not in ('activity_summary', 'characteristic')):
                    prior = db.execute('SELECT payload FROM revisions WHERE connection_id=? AND revision_id=?',
                                       (cid, head['revision_id'])).fetchone()
                    _, current = decode(cipher.decrypt(prior['payload']))
                    reuse_head = current['operation'] == 'delete'
                if reuse_head:
                    links.append(head['revision_id'])
                    continue
                version = head['revision'] + 1 if head else 1
                encrypted = cipher.encrypt(canonical([upstream, record]))
                rid = db.execute('''INSERT INTO revisions(connection_id,resource,key_hash,revision,payload,
                    archive_id,payload_hash,sequence) VALUES(?,?,?,?,?,?,?,?)''',
                    (*index, version, encrypted, batch.archive_id, digest, ctx['acquisition_sequence'])).lastrowid
                db.execute('INSERT OR REPLACE INTO heads VALUES(?,?,?,?)', (*index, rid))
                links.append(rid)
                created += 1
            db.execute('INSERT INTO pages VALUES(?,?,?,?,?,?,?,?)',
                       (*key, ordinal, batch.archive_id, batch.payload_hash, len(records or ()), created, records is None))
            db.executemany('INSERT INTO page_revisions VALUES(?,?,?)', ((cid, batch.archive_id, rid) for rid in links))
            db.execute('UPDATE streams SET state=?,ordinal=ordinal+1 WHERE connection_id=? AND stream=?',
                       ('completed' if page['terminal'] else 'open', *key))
            db.execute('UPDATE bindings SET last_page=? WHERE connection_id=?', (batch.archive_id, cid))
            return False

    def _records(self, db, cipher, key, page):
        where = ' WHERE connection_id=? AND stream=?'
        count, size, total, digest = db.execute(
            'SELECT count(*),coalesce(sum(size),0),max(total),max(digest) FROM parts' + where, key).fetchone()
        if 'records' in page and not count:
            return page['records']
        try:
            part = page['record_part']
            idx, n, checksum = part['index'], part['total'], part['sha256']
            chunk = base64.b64decode(part['data'], validate=True)
            if (not chunk or type(idx) is not int or type(n) is not int or idx != count or
                    not idx < n <= LIMITS['max_record_parts'] or size + len(chunk) > LIMITS['max_record_bytes']
                    or not re.fullmatch('[a-f0-9]{64}', checksum) or count and (total, digest) != (n, checksum)):
                raise ValueError()
            if idx + 1 < n:
                if page['terminal']:
                    raise ValueError()
                db.execute('INSERT INTO parts VALUES(?,?,?,?,?,?,?)',
                           (*key, idx, n, checksum, len(chunk), cipher.encrypt(chunk)))
                return None
            raw = bytearray()
            for row in db.execute('SELECT chunk FROM parts' + where + ' ORDER BY idx', key):
                raw.extend(cipher.decrypt(row[0]))
            raw.extend(chunk)
            if sha256(raw).hexdigest() != checksum:
                raise ValueError()
            db.execute('DELETE FROM parts' + where, key)
            return [decode(raw)]
        except (ValueError, TypeError, KeyError, Rejection):
            raise Rejection(422, 'INVALID_RECORD_PART') from None

    def _read(self, conn, after, limit, current=False, items=None, page_id=None):
        if self._purged(conn):
            return []
        with self.db(conn) as (db, cipher):
            source = ('revisions JOIN heads USING(connection_id,revision_id,resource,key_hash) WHERE 1'
                      if current else 'revisions WHERE acknowledged=0')
            args = [conn.connection_id, after]
            sql = 'SELECT revisions.* FROM ' + source + ' AND connection_id=? AND revision_id>?'
            if page_id:
                sql += ''' AND revision_id IN (SELECT revision_id FROM page_revisions
                          WHERE connection_id=? AND page_id=?)'''
                args.extend([conn.connection_id, page_id])
            if items:
                sql += ' AND resource IN (' + ','.join('?' for _ in items) + ')'
                args.extend(items)
            rows = []
            for row in db.execute(sql + ' ORDER BY revision_id LIMIT ?', (*args, limit)):
                upstream, record = decode(cipher.decrypt(row['payload']))
                rows.append(ChannelRevision(conn.account_id, conn.connection_id, row['resource'], upstream,
                                            row['revision_id'], row['revision'], record, row['archive_id'],
                                            row['payload_hash'], row['sequence']))
            return rows

    def current(self, conn, after=0, limit=1, items=None):
        return self._read(conn, after, limit, True, items)

    def pending(self, conn, after=0, limit=1, page_id=None):
        return self._read(conn, after, limit, page_id=page_id)

    def pending_count(self, conn, resource=None):
        if self._purged(conn):
            return 0
        with self.db(conn) as (db, _):
            return db.execute('''SELECT count(*) FROM revisions WHERE connection_id=? AND acknowledged=0
                AND (? IS NULL OR resource=?)''', (conn.connection_id, resource, resource)).fetchone()[0]

    def acknowledge(self, conn, revision_id):
        with self.db(conn, True) as (db, _):
            if not db.execute('UPDATE revisions SET acknowledged=1 WHERE connection_id=? AND revision_id=?',
                              (conn.connection_id, revision_id)).rowcount:
                raise HealthError('ACCOUNT_SCOPE', 'Unknown revision for connection')

    @staticmethod
    def _counts(db, key, ordinal=None):
        return db.execute('''SELECT count(DISTINCT revision_id),count(DISTINCT CASE WHEN acknowledged=0 THEN revision_id END) FROM pages
            JOIN page_revisions USING(connection_id,page_id) JOIN revisions USING(connection_id,revision_id)
            WHERE connection_id=? AND stream=? AND (? IS NULL OR ordinal=?)''', (*key, ordinal, ordinal)).fetchone()

    def receipt(self, conn, stream, ordinal=None, duplicate=False, abandon=False):
        key = (conn.connection_id, stream)
        with self.db(conn, abandon) as (db, _):
            where = ' WHERE connection_id=? AND stream=?'
            row = db.execute('SELECT * FROM streams' + where, key).fetchone()
            if not row:
                raise Rejection(404, 'STREAM_NOT_FOUND')
            state = row['state']
            if abandon:
                if state == 'completed':
                    raise Rejection(409, 'STREAM_CLOSED')
                state = 'abandoned'
                db.execute("UPDATE streams SET state='abandoned'" + where, key)
                db.execute('DELETE FROM parts' + where, key)
            waiting = db.execute('SELECT 1 FROM parts' + where, key).fetchone()
            data = dict(account_id=conn.account_id, stream=dict(stream_id=stream, state=state,
                        next_ordinal=row['ordinal'], integration_state=status(waiting, self._counts(db, key)[1])))
            if ordinal is None:
                return 200, data
            p = db.execute('SELECT * FROM pages' + where + ' AND ordinal=?', (*key, ordinal)).fetchone()
            count, pending = self._counts(db, key, ordinal)
            unfinished = db.execute('''SELECT 1 FROM parts WHERE connection_id=? AND stream=?
                AND idx=?''', (*key, row['ordinal'] - ordinal - 1)).fetchone()
            progress = status(p['waiting'] and unfinished, pending)
            errors = [dict(code='INTEGRATION_FAILED', message='Channel data retained for integration.',
                           retryable=True)] if pending else []
            data['page'] = dict(ordinal=ordinal, page_id=p['page_id'], duplicate=duplicate,
                collection=dict(status='accepted', accepted_records=p['accepted'], new_revisions=p['created'],
                                awaiting_parts=bool(p['waiting'])),
                integration=dict(status=progress, confirmed_revisions=count-pending,
                                 pending_revisions=pending, errors=errors))
            return (200 if progress == 'complete' else 202), data

    def coverage_entries(self, conn):
        if self._purged(conn):
            return []
        entries = []
        with self.db(conn) as (db, cipher):
            for row in db.execute("SELECT * FROM streams WHERE connection_id=? AND state='completed'",
                                  (conn.connection_id,)):
                _, selection = decode(cipher.decrypt(row['scope']))
                kind = selection['kind']
                pending = self._counts(db, (conn.connection_id, row['stream']))[1]
                start = end = None
                if kind in ('time', 'report_day'):
                    convert = instant if kind == 'time' else str
                    start, end = convert(selection['start']), convert(selection['end'])
                entries.append(dict(resource=row['resource'], kind=kind, timezone=selection.get('timezone'),
                                    stream_id=row['stream'], floor=start, collected_through=end,
                                    integrated_through=None if pending else end, pending_projections=pending,
                                    integration_state=status(False, pending)))
        return entries
