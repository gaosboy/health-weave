"""Channel integration, association lookup and atomic replacement."""
from dataclasses import asdict, dataclass, replace
import json
from uuid import NAMESPACE_URL, uuid5

from .service import encode
from . import profile, sleep
from ..language.health.entities import BloodPressure, EntityRelation, HeartRate, MODEL_VERSION, decode_payload
from ..language.integration import IntegrationResult
from ..language.models import HealthError, safe_id


ASSOCIATION_PAGE_BYTES = 4 * 1024 * 1024
CONTEXT_QUERY_LIMIT = 16


def related(db, owner, *, channel_record_id=None, entity_id=None, limit=100,
            cursor=None, include_inactive=False, connection_id=None, with_payload=False):
    if (channel_record_id is None) == (entity_id is None):
        raise HealthError('INVALID_ASSOCIATION', 'Supply exactly one channel record ID or entity ID')
    if type(limit) is not int or not 1 <= limit <= 1000 or type(include_inactive) is not bool:
        raise HealthError('INVALID_ASSOCIATION', 'Invalid association limit or activity filter')
    if entity_id is not None:
        row = db.execute(
            'SELECT channel_record_id FROM unified_records WHERE account_id=? AND entity_id=? AND (? OR active=1)',
            (owner, safe_id(entity_id), include_inactive)).fetchone()
        channel_record_id = row[0] if row else None
    else:
        safe_id(channel_record_id)
    row = db.execute("""
        SELECT r.*, c.source FROM channel_records r JOIN connections c USING(connection_id, account_id)
        WHERE r.account_id=? AND r.channel_record_id=? AND c.status='active'
        AND (? IS NULL OR r.connection_id=?)
    """, (owner, channel_record_id, connection_id, connection_id)).fetchone()
    if row is None:
        raise HealthError('RECORD_NOT_FOUND', 'Record association is not available for this scope')

    version = db.execute('SELECT data_revision FROM accounts WHERE account_id=?', (owner,)).fetchone()[0]
    scope = [owner, channel_record_id, version, include_inactive]
    after = ''
    if cursor is not None:
        try:
            if not isinstance(cursor, str) or len(cursor) > 1024:
                raise ValueError()
            previous_scope, after = json.loads(cursor)
            if previous_scope != scope:
                raise ValueError()
            safe_id(after)
        except (TypeError, ValueError, HealthError):
            raise HealthError('INVALID_CURSOR', 'Association cursor does not match this scope or revision') from None

    columns = 'entity_id, child_key, entity_type, active, revision'
    if with_payload:
        columns += ', start, end, reporting_date, payload_json, field_states_json'
    records, used_bytes, next_cursor = [], 0, None
    for child in db.execute(
        f'SELECT {columns} FROM unified_records WHERE account_id=? AND channel_record_id=? '
        'AND entity_id>? AND (? OR active=1) ORDER BY entity_id LIMIT ?',
        (owner, channel_record_id, after, include_inactive, limit + 1)):
        size = sum(len(child[key].encode()) for key in ('payload_json', 'field_states_json')) if with_payload else 0
        if size > ASSOCIATION_PAGE_BYTES:
            raise HealthError('QUERY_RECORD_TOO_LARGE', 'An associated record exceeds the query byte budget')
        if len(records) == limit or used_bytes + size > ASSOCIATION_PAGE_BYTES:
            next_cursor = encode([scope, records[-1]['entity_id']])
            break
        item = dict(child)
        item['active'] = bool(item['active'])
        if with_payload:
            item['payload'] = decode_payload(item['entity_type'], json.loads(item.pop('payload_json')))
            item['field_states'] = json.loads(item.pop('field_states_json'))
        records.append(item)
        used_bytes += size
    result = {'channel_record': dict(row), 'records': records, 'next_cursor': next_cursor}
    pairs = db.execute('''SELECT * FROM pressure_members WHERE account_id=? AND
        (channel_record_id=? OR member_record_id=?)''', (owner, channel_record_id, channel_record_id)).fetchall()
    if pairs:
        result['pressure_members'] = [dict(pair) for pair in pairs]
    return result


@dataclass
class RuleContext:
    _db: object
    _owner: str
    _connection: str
    queries: int = 0

    def _related(self, **filters):
        if self.queries >= CONTEXT_QUERY_LIMIT:
            raise HealthError('INTEGRATION_QUERY_BUDGET', 'Channel rule exceeded its association query budget')
        self.queries += 1
        return related(self._db, self._owner, connection_id=self._connection, with_payload=True, **filters)

    def related_by_channel_record(self, channel_record_id, **options):
        return self._related(channel_record_id=channel_record_id, **options)

    def related_by_entity(self, entity_id, **options):
        return self._related(entity_id=entity_id, **options)


def _utc(value):
    from .channel_sync import parse_boundary
    return parse_boundary(value, 'time') if value is not None else None


def _replace_outputs(db, conn, revision, result, version):
    owner, record_id = conn.account_id, revision.channel_record_id
    current = {row['child_key']: row for row in db.execute(
        'SELECT entity_id,child_key,entity_type,active FROM unified_records WHERE account_id=? AND channel_record_id=?',
        (owner, record_id))}
    evidence = {
        'model_version': MODEL_VERSION, 'source': conn.source, 'connection_id': conn.connection_id,
        'account_id': owner,
        'resource': revision.resource, 'channel_record_id': record_id,
        'channel_revision_id': revision.revision_id, 'archive_id': revision.archive_id,
        'payload_hash': revision.payload_hash, 'integrator_version': version,
        'rule': result.rule, 'rule_version': result.rule_version,
    }
    ids = {}
    details = {p.payload.sample_group for p in result.outputs if isinstance(p.payload, HeartRate)
               and p.payload.sample_group and p.payload.kind != 'window_summary'}
    outputs = [p for p in result.outputs if not (isinstance(p.payload, HeartRate)
               and p.payload.kind == 'window_summary' and p.payload.sample_group in details)]
    pressures = [p for p in outputs if isinstance(p.payload, BloodPressure)]
    if len(pressures) > 1 or (pressures and pressures[0].payload.systolic.correlation_id != revision.upstream_id):
        raise HealthError('INVALID_INTEGRATION', 'Pressure pair requires its own correlation revision')
    if pressures or any(r['entity_type'] == 'blood_pressure' for r in current.values()):
        db.execute('DELETE FROM pressure_members WHERE account_id=? AND channel_record_id=?', (owner, record_id))
    for output in outputs:
        key = output.key
        if not isinstance(key, str) or len(key) > 512 or key in ids:
            raise HealthError('INVALID_INTEGRATION', 'Expected a distinct stable child key for each output')
        previous = current.get(key)
        if previous and previous['entity_type'] != output.entity_type:
            raise HealthError('INVALID_INTEGRATION', 'A child key cannot change entity type')
        # Evidence and identity are always assigned by the framework.
        source_details = output.lineage.get('source', {})
        if not isinstance(source_details, dict):
            raise HealthError('INVALID_INTEGRATION', 'Source lineage must be a mapping')
        identity_fields = ('account_id', 'connection_id', 'resource', 'channel_record_id',
                           'channel_revision_id', 'archive_id', 'payload_hash')
        if any(claims[key] != evidence[key]
               for claims in (output.lineage, source_details)
               for key in identity_fields if key in claims):
            raise HealthError('CANDIDATE_SCOPE', 'Output lineage does not match the input revision')
        lineage = {**output.lineage, **evidence, 'source': {**source_details, **evidence},
                   'evidence': evidence,
                   'source_event_start': output.start, 'source_event_end': output.end}
        if output.entity_type == 'sleep':
            # Derived coverage may temporarily supply a value absent from the source.
            lineage['source_field_states'] = output.field_states
        if output.native_source:
            lineage['native_source'] = output.native_source
        if isinstance(output.payload, BloodPressure):
            lineage['members'] = {name: asdict(getattr(output.payload, name)) for name in ('systolic', 'diastolic')}
        if output.origin_identity:
            lineage['origin_identity'] = asdict(output.origin_identity)
        values = (_utc(output.start), _utc(output.end), output.reporting_date, encode(output.payload),
                  encode(output.field_states), encode(lineage))
        ids[key] = previous['entity_id'] if previous else str(uuid5(
            NAMESPACE_URL, 'health-weave/entity/' + encode([owner, record_id, key])))
        if previous:
            db.execute('''UPDATE unified_records SET active=1, revision=revision+1, start=?, end=?,
                reporting_date=?,payload_json=?,field_states_json=?,lineage_json=? WHERE entity_id=?''',
                (*values, previous['entity_id']))
        else:
            db.execute('INSERT INTO unified_records VALUES(?,?,?,?,?,1,1,?,?,?,?,?,?)',
                       (ids[key], owner, record_id, key, output.entity_type, *values))
    db.executemany('UPDATE unified_records SET active=0,revision=revision+1 WHERE entity_id=?',
                   ((row['entity_id'],) for key, row in current.items() if key not in ids and row['active']))
    for output in outputs:
        payload = output.payload
        relations = (payload,) if isinstance(payload, EntityRelation) else getattr(payload, 'relations', ())
        for relation in relations:
            for ref in (relation.target, relation.subject):
                if ref and ref.entity_id and not db.execute('''SELECT 1 FROM unified_records JOIN channel_records
                    USING(account_id,channel_record_id) WHERE account_id=? AND connection_id=?
                    AND entity_id=? AND active=1''', (owner, conn.connection_id, ref.entity_id)).fetchone():
                    raise HealthError('CANDIDATE_SCOPE', 'Entity reference is outside this connection')
    for output in pressures:
        for role in ('systolic', 'diastolic'):
            member = getattr(output.payload, role)
            member_record = replace(revision, resource=member.resource or revision.resource,
                                    upstream_id=member.member_id).channel_record_id
            if member_record == record_id:
                raise HealthError('INVALID_INTEGRATION', 'Pressure correlation cannot be its own member')
            db.execute('INSERT INTO pressure_members VALUES(?,?,?,?,?,?)',
                       (owner, record_id, role, member_record, ids[output.key], member.conversion))
    profile.replace_fields(db, evidence, result, ids)
    sleep.maintain(db, conn, current, outputs, ids)


def _existing(db, conn, revision, version):
    if not db.execute("""SELECT 1 FROM connections WHERE account_id=? AND connection_id=?
            AND source=? AND status='active'""", (conn.account_id, conn.connection_id, conn.source)).fetchone():
        raise HealthError('CANDIDATE_SCOPE', 'Invalid channel connection')
    receipt = (conn.account_id, conn.connection_id, revision.revision_id, version)
    if db.execute('SELECT 1 FROM channel_integration_receipts WHERE account_id=? AND connection_id=? '
                  'AND revision_id=? AND integrator_version=?', receipt).fetchone():
        return 'done'
    head = db.execute('SELECT acquisition_sequence FROM channel_records WHERE account_id=? AND channel_record_id=?',
                      (conn.account_id, revision.channel_record_id)).fetchone()
    if head and head[0] > revision.acquisition_sequence:
        return 'superseded'
    return None


def integrate(engine, conn, revision, guard):
    if (revision.account_id, revision.connection_id) != (conn.account_id, conn.connection_id):
        raise HealthError('CANDIDATE_SCOPE', 'Channel revision belongs to a different owner or connection')
    integrator = engine.integrators[conn.source]
    version = safe_id(integrator.version)
    result = None
    with engine.repository.connect() as db:
        db.execute('BEGIN')
        previous = _existing(db, conn, revision, version)
        base = db.execute('SELECT data_revision FROM accounts WHERE account_id=?', (conn.account_id,)).fetchone()[0]
        context = RuleContext(db, conn.account_id, conn.connection_id)
        if previous is None:
            result = integrator.integrate(revision, context)
            if not isinstance(result, IntegrationResult):
                raise HealthError('INVALID_INTEGRATION', 'Channel integrator must return an IntegrationResult')

    with guard(), engine.repository.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        previous = _existing(db, conn, revision, version)
        if previous == 'done':
            return False
        if previous == 'superseded':
            disposition, rule, rule_version = 'superseded', None, None
        else:
            current = db.execute('SELECT data_revision FROM accounts WHERE account_id=?', (conn.account_id,)).fetchone()[0]
            if result is None or (context.queries and base != current):
                raise HealthError('INTEGRATION_CHANGED', 'Association state changed during integration', retryable=True)
            disposition, rule, rule_version = result.disposition, result.rule, result.rule_version
            db.execute("""
                INSERT INTO channel_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(account_id, channel_record_id) DO UPDATE SET
                    revision_id=excluded.revision_id, acquisition_sequence=excluded.acquisition_sequence,
                    integrator_version=excluded.integrator_version, rule=excluded.rule,
                    rule_version=excluded.rule_version, disposition=excluded.disposition,
                    archive_id=excluded.archive_id, payload_hash=excluded.payload_hash
            """, (conn.account_id, conn.connection_id, revision.channel_record_id, revision.resource,
                  revision.revision_id, revision.acquisition_sequence, version, rule, rule_version,
                  disposition, revision.archive_id, revision.payload_hash))
            _replace_outputs(db, conn, revision, result, version)
            db.execute('UPDATE accounts SET data_revision=data_revision+1 WHERE account_id=?', (conn.account_id,))
        db.execute('INSERT INTO channel_integration_receipts VALUES(?,?,?,?,?,?,?)',
                   (conn.account_id, conn.connection_id, revision.revision_id, version, disposition, rule, rule_version))
    return disposition != 'superseded'
