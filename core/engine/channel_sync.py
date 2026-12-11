"""Channel-first sync orchestration. Platform protocols and stores remain in Link."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone as utc_timezone
import fcntl
import json
import os
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .channel_integration import integrate, related
from .service import encode
from ..infrastructure.files import writer_lock
from ..language.models import HealthError, HealthRecord, QueryResult, now, instant
from ..language.progress import ProgressSink


QUERY_PAGE_BYTES = 4 * 1024 * 1024

def add_error(errors, error):
    """Bounded safe summaries: failed revision counts do not become a RAM queue."""
    key = tuple(error.get(k) for k in ('code', 'resource', 'connection_id', 'stage'))
    for existing in errors:
        if tuple(existing.get(k) for k in ('code', 'resource', 'connection_id', 'stage')) == key:
            existing['count'] = existing.get('count', 1) + error.get('count', 1)
            return
    if len(errors) < 63:
        errors.append(dict(error))
    elif errors[-1].get('code') == 'ADDITIONAL_ERRORS':
        errors[-1]['count'] += error.get('count', 1)
    else:
        errors.append({'code': 'ADDITIONAL_ERRORS', 'message': 'Additional failures retained in pending channel work', 'count': 1})


def extend_errors(errors, failures):
    for failure in failures:
        add_error(errors, failure)


def resources(link):
    values = link.describe().get('resources', [])
    if isinstance(values, dict):
        return {key: value if isinstance(value, dict) else {'window': value} for key, value in values.items()}
    return {item['name']: item for item in values}


def channel_connections(engine, context, account_id, connection_id=None, source=None):
    connections = engine.connections(context, account_id)
    if connection_id:
        connections = [c for c in connections if c.connection_id == connection_id and source in (None, 'all', c.source)]
        if not connections:
            raise HealthError('CONNECTION_SCOPE', 'Connection does not match the requested owner or source')
    elif source and source != 'all':
        connections = [c for c in connections if c.source == source]
    return connections


def is_channel_request(engine, context, account_id, connection_id, source):
    return any(engine.links[c.source].describe().get('channel_model') for c in
               channel_connections(engine, context, account_id, connection_id, source) if c.source in engine.links)


def parse_boundary(value, kind):
    try:
        if kind == 'date':
            return date.fromisoformat(value).isoformat()
        return datetime.fromisoformat(instant(value).replace('Z', '+00:00')).isoformat(timespec='microseconds').replace('+00:00', 'Z')
    except (TypeError, ValueError):
        raise HealthError('INVALID_TIME', 'Use ISO dates or timezone-aware timestamps consistently') from None


class ChannelSyncService:
    def __init__(self, engine):
        self.engine = engine
        self._after = {}

    @contextmanager
    def guard(self, conn):
        with writer_lock(self.engine.paths):
            with self.engine.repository.connect() as db:
                row = db.execute('SELECT account_id,source,status FROM connections WHERE connection_id=?', (conn.connection_id,)).fetchone()
                if not row or tuple(row) != (conn.account_id, conn.source, 'active'):
                    raise HealthError('CONNECTION_UNAVAILABLE', 'Connection is no longer active')
            yield

    @contextmanager
    def lease(self, conn):
        directory = self.engine.paths.data / 'sync-locks'
        directory.mkdir(mode=0o700, exist_ok=True)
        with (directory / conn.connection_id).open('a+b') as stream:
            os.chmod(stream.name, 0o600)
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise HealthError('SYNC_RUNNING', 'A synchronization is already running for this connection', retryable=True) from None
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def _plan(self, conn, link, *, items, mode, start, end, overlap_days, timezone, captured):
        registry = resources(link)
        if items is not None and (not isinstance(items, (tuple, list)) or any(not isinstance(item, str) for item in items)):
            raise HealthError('INVALID_ITEMS', 'Items must be a list of source resource names')
        selected = tuple(registry) if items is None else tuple(dict.fromkeys(items))
        if isinstance(items, str) or not selected or any(item not in registry for item in selected):
            raise HealthError('INVALID_ITEMS', 'Choose a nonempty list of supported source resources')
        selected = tuple(item for item in registry if item in selected)
        if mode not in ('range', 'full', 'incremental'):
            raise HealthError('MODE_UNSUPPORTED', 'Choose range, full or incremental')
        if type(overlap_days) is not int or overlap_days < 0:
            raise HealthError('INVALID_OVERLAP', 'Overlap days must be a nonnegative integer')
        try:
            zone = ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, TypeError, ValueError):
            raise HealthError('INVALID_TIMEZONE', 'Use a valid IANA timezone name') from None
        if mode == 'range' and (start is None or end is None):
            raise HealthError('INVALID_RANGE', 'Range sync requires start and end')
        if mode == 'full' and start is None:
            raise HealthError('INITIAL_START_REQUIRED', 'Full sync requires an explicit historical start')
        if mode == 'incremental' and start is not None:
            raise HealthError('INVALID_RANGE', 'Incremental sync uses resource checkpoints; omit start')
        kind = 'date' if any(registry[item].get('window') == 'date' for item in selected) else ('date' if len(start or end or '') == 10 else 'time')
        for value in (start, end):
            if value is not None and not isinstance(value, str):
                raise HealthError('INVALID_TIME', 'Use ISO date or timestamp strings')
            if value is not None and ((len(value) == 10) != (kind == 'date')):
                raise HealthError('INVALID_RANGE', 'Reporting-date resources require dates; do not mix dates and timestamps')
        latest = (captured.astimezone(zone).date() + timedelta(days=1)).isoformat() if kind == 'date' else captured.isoformat().replace('+00:00', 'Z')
        stop = parse_boundary(end, kind) if end is not None else latest
        if mode != 'range' and stop > latest:
            raise HealthError('INVALID_RANGE', 'Through-latest synchronization cannot end in the future')
        store = link.channel_store()
        plans = []
        for item in selected:
            coverage = store.coverage(conn, item, kind, timezone)
            if mode == 'incremental' and registry[item].get('window') != 'snapshot':
                checkpoint = coverage.get('collected_through')
                if not checkpoint:
                    raise HealthError('INITIAL_SYNC_REQUIRED', 'Run range or full sync first for resource: ' + item)
                point = date.fromisoformat(checkpoint) if kind == 'date' else datetime.fromisoformat(checkpoint.replace('Z', '+00:00'))
                begin = (point - timedelta(days=overlap_days)).isoformat().replace('+00:00', 'Z')
                begin = max(begin, coverage.get('floor') or begin)
            else:
                begin = parse_boundary(start, kind) if start is not None else (captured.astimezone(zone).date().isoformat() if kind == 'date' else (captured - timedelta(seconds=1)).isoformat().replace('+00:00', 'Z'))
            if begin >= stop:
                raise HealthError('INVALID_RANGE', 'End must follow the effective start for resource: ' + item)
            plans.append({'name': item, 'selection': registry[item].get('window'), 'start': None if registry[item].get('window') == 'snapshot' else begin, 'end': None if registry[item].get('window') == 'snapshot' else stop, 'kind': 'snapshot' if registry[item].get('window') == 'snapshot' else kind, 'timezone': timezone})
        return plans

    def _integrate(self, conn, revision, store):
        applied = integrate(self.engine, conn, revision, lambda: self.guard(conn))
        # A core receipt is durable before this independent channel write.
        with self.guard(conn):
            store.acknowledge(conn, revision.revision_id)
        return int(applied)

    def _attempt(self, conn, revision, store, errors):
        try:
            return self._integrate(conn, revision, store)
        except Exception as exc:
            error = exc if isinstance(exc, HealthError) else HealthError(
                'INTEGRATION_FAILED', 'Unified integration failed; channel data retained', retryable=True)
            add_error(errors, {**error.to_dict(), 'resource': revision.resource,
                               'connection_id': conn.connection_id, 'stage': 'integration'})
            return 0

    def drain(self, conn):
        store = self.engine.links[conn.source].channel_store()
        after, applied, errors = self._after.get(conn.connection_id, 0), 0, []
        while pending := store.pending(conn, after=after, limit=1):
            revision = pending[0]
            after = self._after[conn.connection_id] = revision.revision_id
            applied += self._attempt(conn, revision, store, errors)
        return applied, errors

    def related(self, context, account_id='self', **filters):
        with self.engine.repository.connect() as db:
            db.execute('BEGIN')
            owner = self.engine.owner(db, context, account_id)
            return related(db, owner, **filters)

    def reintegrate(self, context, *, account_id='self', connection_id=None, source=None, items=None):
        connections = channel_connections(self.engine, context, account_id, connection_id, source)
        connections = [c for c in connections if c.source in self.engine.integrators and c.status == 'active']
        if not connections:
            raise HealthError('CONNECTION_REQUIRED', 'Select an active channel connection')
        if items is not None and (not isinstance(items, (list, tuple)) or not items or
                any(not isinstance(item, str) or any(item not in resources(self.engine.links[c.source])
                                                     for c in connections) for item in items)):
            raise HealthError('INVALID_ITEMS', 'Choose a nonempty list of supported source resources')
        owner = connections[0].account_id
        operation_id = str(uuid.uuid4())
        with writer_lock(self.engine.paths), self.engine.repository.connect() as db:
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (operation_id, context.actor_account_id, owner,
                        connections[0].connection_id if len(connections) == 1 else None,
                        'channel_reintegrate', None, None, 'running', None, now()))
        errors, applied, examined = [], 0, 0
        for conn in connections:
            try:
                with self.lease(conn):
                    store = self.engine.links[conn.source].channel_store()
                    after = 0
                    while revisions := store.current(conn, after=after, limit=1, items=items):
                        for revision in revisions:
                            after = revision.revision_id
                            examined += 1
                            applied += self._attempt(conn, revision, store, errors)
            except Exception as exc:
                error = exc if isinstance(exc, HealthError) else HealthError(
                    'REINTEGRATION_FAILED', 'Could not read current channel records', retryable=True)
                add_error(errors, {**error.to_dict(), 'connection_id': conn.connection_id})
        status = ('partial' if applied or examined > sum(e.get('count', 1) for e in errors)
                  else 'failed') if errors else 'succeeded'
        with writer_lock(self.engine.paths), self.engine.repository.connect() as db:
            db.execute('UPDATE jobs SET status=?,error_code=? WHERE operation_id=?',
                       (status, errors[0]['code'] if errors else None, operation_id))
            db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (owner,))
        return {'operation_id': operation_id, 'account_id': owner, 'actor_account_id': context.actor_account_id,
                'status': status, 'examined': examined, 'applied': applied, 'errors': errors}

    def run(self, context, *, account_id='self', connection_id=None, source=None, start=None, end=None, mode='range', items=None, overlap_days=7, timezone='UTC', progress=None):
        progress = ProgressSink.wrap(progress)
        connections = channel_connections(self.engine, context, account_id, connection_id, source)
        if not connections or (len(connections) > 1 and source != 'all' and not connection_id):
            raise HealthError('CONNECTION_REQUIRED', 'Choose an unambiguous connection or source=all')
        if any(c.source not in self.engine.links or not self.engine.links[c.source].describe().get('channel_model') for c in connections):
            raise HealthError('SOURCE_COMBINATION', 'Select channel-model connections separately from synthetic demo sources')
        captured = datetime.now(utc_timezone.utc)
        planned = [(conn, self._plan(conn, self.engine.links[conn.source], items=items, mode=mode, start=start, end=end,
                                     overlap_days=overlap_days, timezone=timezone, captured=captured)) for conn in connections]
        operation_id = str(uuid.uuid4())
        owner = connections[0].account_id
        with writer_lock(self.engine.paths), self.engine.repository.connect() as db:
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)', (operation_id, context.actor_account_id, owner, connections[0].connection_id if len(connections) == 1 else None, 'channel_sync', start, end, 'running', None, now()))
        results, errors, applied = [], [], 0
        progress.emit('sync_started', total=sum(len(plans) for _, plans in planned))
        for conn, plans in planned:
            link, local_errors = self.engine.links[conn.source], []
            try:
                with self.lease(conn):
                    count, failures = self.drain(conn)
                    applied += count
                    extend_errors(local_errors, failures)
                    for plan in plans:
                        failures, received, pages = [], 0, 0
                        details = {key: plan[key] for key in ('start', 'end', 'kind', 'timezone')}
                        progress.emit('resource_started', resource=plan['name'], **details)
                        try:
                            options = {'progress': progress} if link.describe().get('progress_events') else {}
                            for page in link.collect(conn, plan['name'], plan['start'], plan['end'], plan['kind'], timezone, operation_id, lambda: self.guard(conn), **options):
                                pages += 1
                                received += page.get('count', page.get('record_count', 0))
                                count, failed = self.drain(conn)
                                applied += count
                                extend_errors(failures, failed)
                        except Exception as exc:
                            error = exc if isinstance(exc, HealthError) else HealthError('COLLECTION_FAILED', 'Source collection failed; durable progress retained', retryable=True)
                            failures.append({**error.to_dict(), 'stage': 'collection', 'resource': plan['name']})
                        coverage = link.channel_store().coverage(conn, plan['name'], plan['kind'], timezone)
                        pending_count = link.channel_store().pending_count(conn, resource=plan['name'])
                        result = {**plan, **coverage, 'connection_id': conn.connection_id, 'pages': pages, 'received': received,
                                  'pending_projections': pending_count, 'errors': failures,
                                  'collection_status': 'failed' if any(e.get('stage') == 'collection' for e in failures) else 'succeeded',
                                  'integration_status': 'pending' if pending_count else 'failed' if any(e.get('stage') == 'collection' for e in failures) else 'succeeded'}
                        results.append(result)
                        progress.emit('resource_finished', resource=plan['name'], received=received,
                                      pending=pending_count, collection_status=result['collection_status'],
                                      integration_status=result['integration_status'],
                                      error_code=failures[0]['code'] if failures else None, **details)
                        extend_errors(local_errors, failures)
            except HealthError as error:
                local_errors.append({**error.to_dict(), 'connection_id': conn.connection_id})
            extend_errors(errors, local_errors)
        useful = any(r['collection_status'] == 'succeeded' or r['pages'] or r['pending_projections'] for r in results)
        status = 'partial' if errors and useful else 'failed' if errors else 'succeeded'
        with writer_lock(self.engine.paths), self.engine.repository.connect() as db:
            db.execute('UPDATE jobs SET status=?,error_code=? WHERE operation_id=?', (status, errors[0]['code'] if errors else None, operation_id))
            db.execute('UPDATE accounts SET coverage_revision=coverage_revision+1 WHERE account_id=?', (owner,))
        return {'operation_id': operation_id, 'actor_account_id': context.actor_account_id, 'account_id': owner,
                'mode': mode, 'requested': {'start': start, 'end': end, 'timezone': timezone}, 'latest': captured.isoformat(), 'status': status, 'applied': applied, 'items': results, 'errors': errors}

    def recover(self, context, account_id='self'):
        applied, errors = 0, []
        connections = self.engine.connections(context, account_id)
        owner = context.actor_account_id if account_id == 'self' else account_id
        for conn in connections:
            link = self.engine.links.get(conn.source)
            if link is None or not link.describe().get('channel_model') or conn.status not in ('active', 'purging'):
                continue
            if conn.status == 'purging':
                link.channel_store().purge(conn)
                continue
            try:
                with self.lease(conn):
                    with self.guard(conn), self.engine.repository.connect() as db:
                        db.execute("UPDATE jobs SET status='failed',error_code='INTERRUPTED' WHERE kind IN ('channel_sync','channel_reintegrate') AND connection_id=? AND status='running'", (conn.connection_id,))
                    for batch in self.engine.archive.scan(conn):
                        try:
                            if isinstance(batch, HealthError):
                                raise batch
                            with self.guard(conn):
                                link.channel_store().ingest(conn, batch)
                        except HealthError as error:
                            add_error(errors, error.to_dict())
                    with self.guard(conn):
                        link.channel_store().reconcile_slices(conn)
                    count, failures = self.drain(conn)
                    applied += count
                    extend_errors(errors, failures)
            except HealthError as error:
                add_error(errors, error.to_dict())
        status = 'partial' if errors and applied else 'failed' if errors else 'succeeded'
        return {'account_id': owner, 'actor_account_id': context.actor_account_id, 'status': status, 'applied': applied, 'errors': errors}

    def purge_rows(self, db, conn):
        before = db.total_changes
        for table in ('channel_records', 'channel_integration_receipts'):
            db.execute(f'DELETE FROM {table} WHERE account_id=? AND connection_id=?',
                       (conn.account_id, conn.connection_id))
        if db.total_changes > before:
            db.execute('UPDATE accounts SET data_revision=data_revision+1 WHERE account_id=?', (conn.account_id,))

    def query(self, context, account_id, entity, start=None, end=None, limit=1000, cursor=None, *, devices=False):
        from ..language.health.entities import ENTITY_TYPES, decode_payload
        allowed = {key for key in ENTITY_TYPES if key.startswith('device_') == devices}
        if entity != 'all' and entity not in allowed:
            raise HealthError('ENTITY_UNSUPPORTED', 'Unknown unified entity type')
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise HealthError('INVALID_LIMIT', 'Query limit must be between 1 and 1000')
        if (start is None) != (end is None):
            raise HealthError('INVALID_RANGE', 'Query start and end must be provided together')
        kind = 'date' if start and len(start) == 10 else 'time'
        if start is not None:
            start, end = parse_boundary(start, kind), parse_boundary(end, kind)
            if start >= end:
                raise HealthError('INVALID_RANGE', 'Query end must follow start')
        with self.engine.repository.connect() as db:
            db.execute('BEGIN')
            owner = self.engine.owner(db, context, account_id)
            revision = db.execute('SELECT data_revision,coverage_revision FROM accounts WHERE account_id=?', (owner,)).fetchone()
            after = ''
            if cursor:
                try:
                    token = json.loads(cursor)
                    if (token['owner'], token['entity'], token['revision'], token['start'], token['end'], token.get('devices', False)) != (owner, entity, revision[0], start, end, devices):
                        raise ValueError()
                    after = token['after']
                except (ValueError, TypeError, KeyError):
                    raise HealthError('INVALID_CURSOR', 'Query cursor does not match this scope or data revision') from None
            conditions, values = ['account_id=?', 'active=1', 'entity_id>?', 'entity_type IN (' + ','.join('?' for _ in allowed) + ')'], [owner, after, *sorted(allowed)]
            if entity != 'all':
                conditions.append('entity_type=?')
                values.append(entity)
            if start is not None:
                conditions.append(('reporting_date' if kind == 'date' else 'start') + '>=?')
                conditions.append(('reporting_date' if kind == 'date' else 'start') + '<?')
                values.extend((start, end))
            rows, used_bytes, more = [], 0, False
            for row in db.execute('SELECT * FROM unified_records WHERE ' + ' AND '.join(conditions) + ' ORDER BY entity_id LIMIT ?', (*values, limit + 1)):
                size = sum(len(row[key].encode()) for key in ('payload_json', 'field_states_json', 'lineage_json'))
                if size > QUERY_PAGE_BYTES:
                    raise HealthError('QUERY_RECORD_TOO_LARGE', 'A unified record exceeds the query byte budget; channel evidence is retained')
                if len(rows) >= limit or used_bytes + size > QUERY_PAGE_BYTES:
                    more = True
                    break
                rows.append(row)
                used_bytes += size
            def record(row):
                states = json.loads(row['field_states_json'])
                state = 'pending' if 'pending' in states.values() else 'unscorable' if 'unscorable' in states.values() else 'complete'
                if state == 'complete' and row['reporting_date'] and row['reporting_date'] >= datetime.now(utc_timezone.utc).date().isoformat():
                    state = 'provisional'
                return HealthRecord(row['entity_id'], owner, row['revision'], decode_payload(row['entity_type'], json.loads(row['payload_json'])),
                                    {**json.loads(row['lineage_json']), 'field_states': states}, row['entity_type'], '2', row['start'], row['end'], row['reporting_date'], states, state)
            records = tuple(record(row) for row in rows)
            next_cursor = encode({'owner': owner, 'entity': entity, 'revision': revision[0], 'start': start, 'end': end, 'after': rows[-1]['entity_id'], 'devices': devices}) if more else None
            channels, pending = [], 0
            for connection in self.engine.connections(context, owner):
                link = self.engine.links.get(connection.source)
                if not link or connection.status != 'active' or not link.describe().get('channel_model'):
                    continue
                store = link.channel_store()
                pending += store.pending_count(connection)
                channels.extend({'source': connection.source, 'connection_id': connection.connection_id, **coverage} for coverage in store.coverage_entries(connection))
            return QueryResult(owner, revision[0], revision[1], records, {'scope': 'unified channel projections', 'next_cursor': next_cursor, 'pending_batches': pending, 'channels': channels})
