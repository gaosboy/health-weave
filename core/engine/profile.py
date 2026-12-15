"""Current profile fields and their independently replaceable source evidence."""
from dataclasses import asdict
import json

from .service import encode
from ..language.health.entities import HealthProfile, PROFILE_UNITS, ProfileField

RULE = 'latest-field-v1'
MEASUREMENTS = {'body_height': 'height_m', 'body_weight': 'weight_kg'}


def read_profile(engine, context, account_id):
    with engine.repository.connect() as db:
        db.execute('BEGIN')
        owner = engine.owner(db, context, account_id)
        revision = db.execute('SELECT data_revision FROM accounts WHERE account_id=?', (owner,)).fetchone()[0]
        values = {}
        fields = {name: dict(state='not_reported', observed_at=None, evidence=[]) for name in PROFILE_UNITS}
        for row in db.execute('SELECT * FROM profile_fields WHERE account_id=?', (owner,)):
            values[row['name']] = json.loads(row['value_json'])
            fields[row['name']] = json.loads(row['details_json'])
        return dict(account_id=owner, data_revision=revision, profile=asdict(HealthProfile(**values)), fields=fields)


def refresh(db, owner, names):
    for name in names:
        db.execute('DELETE FROM profile_fields WHERE account_id=? AND name=?', (owner, name))
        # Keep the latest read diagnostics separate from the effective value.
        def latest(predicate):
            return db.execute(f'''
                SELECT * FROM profile_candidates WHERE account_id=? AND name=? AND {predicate}
                AND observed_at=(SELECT MAX(observed_at) FROM profile_candidates
                    WHERE account_id=? AND name=? AND {predicate})
                ORDER BY channel_record_id,child_key''', (owner, name, owner, name)).fetchall()

        valid = latest("state IN ('present','explicit_null')")
        diagnostics = latest("state NOT IN ('present','explicit_null')")
        rows = valid or diagnostics
        if not rows:
            continue
        first = rows[0]
        conflict = len({json.loads(row['value_json']) for row in rows}) > 1
        details = dict(state='conflict' if conflict else first['state'], observed_at=first['observed_at'],
                       basis=RULE, evidence=[json.loads(row['evidence_json']) for row in rows],
                       diagnostics=[json.loads(row['evidence_json']) for row in diagnostics])
        db.execute('INSERT INTO profile_fields VALUES(?,?,?,?,?,?)',
                   (owner, name, first['channel_record_id'], first['child_key'],
                    'null' if conflict else first['value_json'], encode(details)))


def replace_fields(db, evidence, result, ids):
    from .channel_sync import parse_boundary
    owner, record = evidence['account_id'], evidence['channel_record_id']
    affected = {r[0] for r in db.execute(
        'SELECT name FROM profile_candidates WHERE account_id=? AND channel_record_id=?', (owner, record))}
    items = []
    for output in result.outputs:
        if name := MEASUREMENTS.get(output.entity_type):
            item = ProfileField(name, getattr(output.payload, name), output.end or output.start, PROFILE_UNITS[name])
            items.append((item, output.key, ids[output.key]))
    for item in result.profile:
        if item.name in MEASUREMENTS.values():
            raise ValueError('Project height and weight as measurements')
        items.append((item, 'field', None))

    if not affected and not items:
        return
    if result.disposition == 'deleted':
        db.execute('DELETE FROM profile_candidates WHERE account_id=? AND channel_record_id=?', (owner, record))
    else:
        # Measurements are complete projection sets. Characteristic snapshots can be sparse.
        affected.intersection_update(MEASUREMENTS.values())
        for name in affected:
            db.execute('DELETE FROM profile_candidates WHERE account_id=? AND channel_record_id=? AND name=?',
                       (owner, record, name))
    for item, key, entity_id in items:
        affected.add(item.name)
        if item.state not in ('present', 'explicit_null'):
            key = 'diagnostic'
        elif not entity_id:
            db.execute('DELETE FROM profile_candidates WHERE account_id=? AND channel_record_id=? AND name=?',
                       (owner, record, item.name))
        ref = {**evidence, **asdict(item), 'entity_id': entity_id}
        db.execute('INSERT OR REPLACE INTO profile_candidates VALUES(?,?,?,?,?,?,?,?)',
                   (owner, record, item.name, key, parse_boundary(item.observed_at, 'time'),
                    item.state, encode(item.value), encode(ref)))
    refresh(db, owner, affected)
