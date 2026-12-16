from dataclasses import asdict
import hashlib
import json
import shutil
import uuid
from .service import encode
from ..infrastructure.files import writer_lock
from ..infrastructure.output_roots import output_roots
from ..language.health.observation import Observation
from ..language.models import ArchivedBatch, Connection, HealthError, MergeInput, TimeRange, now
from ..language.policies import IntegrationPolicy


class SyncService:
    def __init__(self, engine):
        self.engine = engine

    def _policy(self, db, owner):
        row = db.execute('SELECT policy_json FROM policies WHERE account_id=?', (owner,)).fetchone()
        data = json.loads(row[0]) if row else {}
        if 'sources' in data:
            data['sources'] = tuple(data['sources'])
        return IntegrationPolicy(**data)

    def _candidates(self, db, owner):
        candidates = {}
        mapped = {}
        for row in db.execute('SELECT h.*, b.batch_json FROM source_heads h JOIN batches b ON h.archive_id=b.archive_id WHERE h.account_id=?', (owner,)):
            batch = ArchivedBatch(**json.loads(row['batch_json']))
            if batch.archive_id not in mapped:
                conn_row = db.execute('SELECT * FROM connections WHERE connection_id=?', (batch.connection_id,)).fetchone()
                conn = Connection(**dict(conn_row))
                if conn.source not in self.engine.links:
                    raise HealthError('REPLAY_INCOMPLETE', 'A required source adapter is unavailable')
                mapped[batch.archive_id] = (conn, self.engine.links[conn.source].normalize(conn, batch))
            conn, batch_candidates = mapped[batch.archive_id]
            candidate = next((c for c in batch_candidates if c.upstream_id == row['upstream_id']), None)
            if candidate is None:
                raise HealthError('REPLAY_INCOMPLETE', 'Evidence cannot reconstruct the source head')
            self._validate_candidate(candidate, conn, batch)
            if candidate.source_revision != row['source_revision'] or self._content_hash(candidate) != row['content_hash']:
                raise HealthError('REPLAY_INCOMPLETE', 'Mapper cannot reconstruct the committed source state; use compatible code')
            candidates[candidate.key] = candidate
        return candidates

    @staticmethod
    def _content_hash(candidate):
        return hashlib.sha256(encode({'observation': asdict(candidate.observation) if candidate.observation else None, 'deleted': candidate.deleted}).encode()).hexdigest()

    def _validate_candidate(self, candidate, conn, batch):
        if (candidate.account_id, candidate.connection_id, candidate.source, candidate.evidence) != (conn.account_id, conn.connection_id, conn.source, batch):
            raise HealthError('INVALID_CANDIDATE', 'Mapped candidate has inconsistent ownership or evidence')
        if not isinstance(candidate.upstream_id, str) or not candidate.upstream_id or isinstance(candidate.source_revision, bool) or not isinstance(candidate.source_revision, int) or candidate.source_revision < 1:
            raise HealthError('INVALID_CANDIDATE', 'Source identity and positive revision are required')
        if not candidate.deleted and not isinstance(candidate.observation, Observation):
            raise HealthError('INVALID_CANDIDATE', 'A typed observation is required')

    def _merge(self, db, owner, candidates, policy):
        if 'observation' not in self.engine.merges:
            raise HealthError('MERGE_UNAVAILABLE', 'No observation merge adapter is configured')
        active = tuple(c for c in candidates.values() if not c.deleted)
        result = self.engine.merges['observation'].merge(MergeInput(owner, active, policy))
        expected = {c.key: c for c in active}
        seen = set()
        groups = set()
        if result.account_id != owner:
            raise HealthError('INVALID_MERGE', 'Merge output belongs to another owner')
        for record in result.records:
            if not isinstance(record.group_key, str) or not record.group_key or record.group_key in groups or not record.members or record.selected not in record.members:
                raise HealthError('INVALID_MERGE', 'Invalid merge grouping')
            groups.add(record.group_key)
            for c in record.members:
                if c.key in seen or expected.get(c.key) != c:
                    raise HealthError('INVALID_MERGE', 'Merge output contains untrusted or repeated candidates')
                if c.observation.semantic_key != record.selected.observation.semantic_key:
                    raise HealthError('INVALID_MERGE', 'Observation groups must share metric, unit, method and time range')
                seen.add(c.key)
        if seen != set(expected):
            raise HealthError('INVALID_MERGE', 'Merge output omits candidates')
        changed = False
        for record in result.records:
            selected = record.selected
            def evidence(c):
                return {'source': c.source, 'connection_id': c.connection_id, 'upstream_id': c.upstream_id,
                        'archive_id': c.evidence.archive_id, 'payload_hash': c.evidence.payload_hash,
                        'source_revision': c.source_revision, 'mapper_version': c.mapper_version}
            lineage = {'selected': evidence(selected), 'candidates': [evidence(c) for c in record.members],
                       'merge_adapter_id': result.adapter_id, 'merge_version': result.adapter_version,
                       'policy_id': policy.policy_id, 'policy_version': policy.version, 'decision_reason': record.reason}
            payload, lineage_json = encode(selected.observation), encode(lineage)
            existing = db.execute('SELECT * FROM records WHERE account_id=? AND group_key=?', (owner, record.group_key)).fetchone()
            if existing:
                if existing['payload_json'] == payload and existing['lineage_json'] == lineage_json and existing['active']:
                    continue
                db.execute('UPDATE records SET payload_json=?,lineage_json=?,revision=revision+1,active=1 WHERE entity_id=?', (payload, lineage_json, existing['entity_id']))
            else:
                db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,1)', (str(uuid.uuid4()), owner, record.group_key, 1, payload, lineage_json))
            changed = True
        for row in db.execute('SELECT entity_id,group_key FROM records WHERE account_id=? AND active=1', (owner,)).fetchall():
            if row['group_key'] not in groups:
                db.execute('UPDATE records SET active=0,revision=revision+1 WHERE entity_id=?', (row['entity_id'],))
                changed = True
        if changed:
            db.execute('UPDATE accounts SET data_revision=data_revision+1 WHERE account_id=?', (owner,))

    def _register(self, batch):
        with self.engine.repository.connect() as db:
            db.execute("INSERT OR IGNORE INTO batches VALUES(?,?,?,?,'pending',NULL)", (batch.archive_id, batch.account_id, batch.connection_id, encode(batch)))

    def _apply(self, conn, batch):
        with self.engine.repository.connect() as db:
            if db.execute('SELECT status FROM batches WHERE archive_id=?', (batch.archive_id,)).fetchone()[0] == 'applied':
                return False
        incoming = self.engine.links[conn.source].normalize(conn, batch)
        for candidate in incoming:
            self._validate_candidate(candidate, conn, batch)
        with self.engine.repository.connect() as db:
            if db.execute('SELECT status FROM batches WHERE archive_id=?', (batch.archive_id,)).fetchone()[0] == 'applied':
                return False
            candidates = self._candidates(db, conn.account_id)
            for candidate in incoming:
                content_hash = self._content_hash(candidate)
                old = db.execute('SELECT * FROM source_heads WHERE account_id=? AND connection_id=? AND upstream_id=?', (conn.account_id, conn.connection_id, candidate.upstream_id)).fetchone()
                if old:
                    if candidate.source_revision < old['source_revision']:
                        continue
                    if candidate.source_revision == old['source_revision'] and content_hash != old['content_hash']:
                        raise HealthError('SOURCE_CONFLICT', 'Same source revision has inconsistent content')
                    if content_hash == old['content_hash'] and candidate.source_revision == old['source_revision']:
                        continue
                candidates[candidate.key] = candidate
                db.execute('INSERT OR REPLACE INTO source_heads VALUES(?,?,?,?,?,?,?)', (conn.account_id, conn.connection_id, candidate.upstream_id, batch.archive_id, candidate.source_revision, content_hash, int(candidate.deleted)))
            self._merge(db, conn.account_id, candidates, self._policy(db, conn.account_id))
            db.execute("UPDATE batches SET status='applied',error_code=NULL WHERE archive_id=?", (batch.archive_id,))
        return True

    def _job(self, context, owner, conn, kind, window=None):
        operation_id = str(uuid.uuid4())
        with self.engine.repository.connect() as db:
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)', (operation_id, context.actor_account_id, owner, conn.connection_id if conn else None, kind, window.start if window else None, window.end if window else None, 'running', None, now()))
        return operation_id

    def _finish(self, context, owner, job, applied, errors):
        status = 'partial' if errors and applied else 'failed' if errors else 'succeeded'
        with self.engine.repository.connect() as db:
            db.execute('UPDATE jobs SET status=?,error_code=? WHERE operation_id=?', (status, errors[0]['code'] if errors else None, job))
            db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (owner,))
        return {'operation_id': job, 'actor_account_id': context.actor_account_id, 'account_id': owner, 'status': status, 'applied': applied, 'errors': errors}

    def _consume(self, conn, batch):
        if not isinstance(batch, ArchivedBatch) or (batch.account_id, batch.connection_id, batch.source) != (conn.account_id, conn.connection_id, conn.source):
            raise HealthError('EVIDENCE_MISMATCH', 'Fetched archive reference does not match the selected owner and connection')
        self._register(batch)
        try:
            return int(self._apply(conn, batch))
        except Exception as exc:
            error = exc if isinstance(exc, HealthError) else HealthError('PROCESSING_FAILED', 'Processing failed; evidence retained for recovery', retryable=True)
            with self.engine.repository.connect() as db:
                db.execute("UPDATE batches SET status='failed',error_code=? WHERE archive_id=? AND status!='applied'", (error.code, batch.archive_id))
            raise error from None

    def run(self, context, *, account_id='self', connection_id=None, source=None, start=None, end=None, mode='range', items=None, overlap_days=7, timezone='UTC', progress=None):
        from .channel_sync import ChannelSyncService, is_channel_request, channel_connections
        selected = channel_connections(self.engine, context, account_id, connection_id, source)
        push = [c for c in selected if c.source in self.engine.links and
                self.engine.links[c.source].describe().get('push') and c.status == 'active']
        if push:
            pulls = [c for c in selected if c not in push and c.status == 'active']
            results = [self.run(context, account_id=account_id, connection_id=c.connection_id,
                                start=start, end=end, mode=mode, items=items, overlap_days=overlap_days,
                                timezone=timezone, progress=progress) for c in pulls]
            errors = [e for result in results for e in result['errors']]
            return dict(account_id=push[0].account_id, actor_account_id=context.actor_account_id,
                        status='partial' if errors else 'succeeded', errors=errors,
                        applied=sum(result['applied'] for result in results), results=results,
                        push=[dict(connection_id=c.connection_id, source=c.source, status='push_only') for c in push])
        if is_channel_request(self.engine, context, account_id, connection_id, source):
            return ChannelSyncService(self.engine).run(context, account_id=account_id, connection_id=connection_id, source=source, start=start, end=end, mode=mode, items=items, overlap_days=overlap_days, timezone=timezone, progress=progress)
        if mode != 'range':
            raise HealthError('MODE_UNSUPPORTED', 'Synthetic source currently supports range mode only')
        window = TimeRange(start, end)
        with writer_lock(self.engine.paths):
            with self.engine.repository.connect() as db:
                owner = self.engine.owner(db, context, account_id)
            connections = self.engine.connections(context, owner)
            if connection_id:
                connections = [c for c in connections if c.connection_id == connection_id]
                if not connections or source not in (None, connections[0].source):
                    raise HealthError('CONNECTION_SCOPE', 'Connection does not match the requested owner or source')
            elif source:
                connections = [c for c in connections if source == 'all' or c.source == source]
            if not connections or (len(connections) > 1 and source != 'all' and not connection_id):
                raise HealthError('CONNECTION_REQUIRED', 'Choose an unambiguous connection or source=all')
            job = self._job(context, owner, None, 'sync', window)
            applied, errors = 0, []
            for conn in connections:
                if conn.status != 'active' or conn.source not in self.engine.links:
                    errors.append({'code': 'CONNECTION_UNAVAILABLE', 'connection_id': conn.connection_id})
                    continue
                try:
                    for batch in self.engine.links[conn.source].fetch(conn, window):
                        try:
                            applied += self._consume(conn, batch)
                        except HealthError as exc:
                            errors.append({**exc.to_dict(), 'connection_id': conn.connection_id})
                except Exception as exc:
                    error = exc if isinstance(exc, HealthError) else HealthError('FETCH_FAILED', 'Source fetch failed; retry the window', retryable=True)
                    errors.append({**error.to_dict(), 'connection_id': conn.connection_id})
            return self._finish(context, owner, job, applied, errors)

    def recover(self, context, account_id='self'):
        from .channel_sync import ChannelSyncService, is_channel_request
        channel_result = ChannelSyncService(self.engine).recover(context, account_id) if is_channel_request(self.engine, context, account_id, None, None) else None
        with writer_lock(self.engine.paths):
            with self.engine.repository.connect() as db:
                owner = self.engine.owner(db, context, account_id)
            with self.engine.repository.connect() as db:
                db.execute("""UPDATE jobs SET status='failed',error_code='INTERRUPTED'
                    WHERE account_id=? AND status='running' AND kind NOT IN ('channel_sync','channel_reintegrate')""", (owner,))
            job = self._job(context, owner, None, 'recovery')
            applied, errors = 0, []
            for conn in self.engine.connections(context, owner):
                try:
                    if conn.status == 'purging':
                        self._cleanup_connection(conn)
                        continue
                    if conn.status == 'pending':
                        self.engine.links[conn.source].bind(conn)
                        with self.engine.repository.connect() as db:
                            db.execute("UPDATE connections SET status='active' WHERE connection_id=?", (conn.connection_id,))
                    if conn.status not in ('active', 'pending') or self.engine.links[conn.source].describe().get('channel_model'):
                        continue
                    for batch in self.engine.archive.scan(conn):
                        try:
                            if isinstance(batch, HealthError):
                                raise batch
                            applied += self._consume(conn, batch)
                        except HealthError as error:
                            errors.append({**error.to_dict(), 'connection_id': conn.connection_id})
                except Exception as exc:
                    error = exc if isinstance(exc, HealthError) else HealthError('RECOVERY_FAILED', 'Recovery failed; original evidence retained')
                    errors.append({**error.to_dict(), 'connection_id': conn.connection_id})
            if channel_result:
                applied += channel_result['applied']
                errors.extend(channel_result['errors'])
            return self._finish(context, owner, job, applied, errors)

    def rebuild(self, context, account_id='self', policy=None):
        with writer_lock(self.engine.paths), self.engine.repository.connect() as db:
            owner = self.engine.owner(db, context, account_id)
            from . import profile, sleep
            db.execute('BEGIN IMMEDIATE')
            profile.refresh(db, owner, profile.PROFILE_UNITS)
            sleep.rebuild(db, owner)
            policy = policy or self._policy(db, owner)
            self._merge(db, owner, self._candidates(db, owner), policy)
            db.execute('INSERT OR REPLACE INTO policies VALUES(?,?)', (owner, encode(policy)))
            return {'account_id': owner, 'actor_account_id': context.actor_account_id, 'status': 'succeeded'}

    def purge_connection(self, context, connection_id, account_id='self'):
        with writer_lock(self.engine.paths):
            with self.engine.repository.connect() as db:
                owner = self.engine.owner(db, context, account_id)
                row = db.execute('SELECT * FROM connections WHERE connection_id=? AND account_id=?', (connection_id, owner)).fetchone()
                if not row:
                    raise HealthError('CONNECTION_SCOPE', 'Connection does not belong to the owner')
                conn = Connection(**dict(row))
                db.execute("UPDATE connections SET status='purging' WHERE connection_id=?", (connection_id,))
                from .channel_sync import ChannelSyncService
                ChannelSyncService(self.engine).purge_rows(db, conn)
                db.execute('DELETE FROM source_heads WHERE account_id=? AND connection_id=?', (owner, connection_id))
                self._merge(db, owner, self._candidates(db, owner), self._policy(db, owner))
                for record in db.execute('SELECT entity_id,lineage_json FROM records WHERE account_id=? AND active=0', (owner,)).fetchall():
                    lineage = json.loads(record['lineage_json'])
                    if any(c['connection_id'] == connection_id for c in lineage['candidates']):
                        db.execute('DELETE FROM records WHERE entity_id=?', (record['entity_id'],))
                db.execute('DELETE FROM batches WHERE connection_id=?', (connection_id,))
                db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (owner,))
            self._cleanup_connection(conn)
            return {'account_id': owner, 'connection_id': connection_id, 'status': 'purged'}

    def _cleanup_connection(self, conn):
        link = self.engine.links.get(conn.source)
        if link and link.describe().get('channel_model'):
            link.channel_store().purge(conn)
        try:
            paths = [self.engine.paths.data / 'archive' / conn.source / conn.connection_id]
            for root in output_roots(self.engine.paths):
                path = root / conn.account_id
                if path.is_symlink() or not path.resolve().is_relative_to(root):
                    raise HealthError('OUTPUT_SCOPE', 'Cleanup output path escapes its registered directory')
                paths.append(path)
            for path in paths:
                if path.exists():
                    shutil.rmtree(path)
        except OSError:
            raise HealthError('CLEANUP_PENDING', 'Data is excluded; filesystem cleanup will resume during recovery', retryable=True) from None
        with self.engine.repository.connect() as db:
            db.execute("UPDATE connections SET status='purged' WHERE connection_id=?", (conn.connection_id,))
