"""Maintain scoped sleep memberships and sweep only affected windows."""
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime
import json

from .service import encode
from ..language.health.entities import StageDurations, decode_payload
from ..language.models import HealthError

RULE = 'sleep-union-v1'
LIMIT = 4096
KINDS = ('sleep', 'sleep_stage_interval', 'sleep_assessment')


def _bounded(db, sql, params):
    rows = db.execute(sql + ' LIMIT ?', (*params, LIMIT + 1)).fetchall()
    if len(rows) > LIMIT:
        raise HealthError('SLEEP_LIMIT', 'Sleep association budget exceeded')
    return rows


def _seconds(start, end):
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def _summary(window, members):
    original = decode_payload('sleep', json.loads(window['original_json']))
    start, end = window['start'], window['end']
    duration = _seconds(start, end)
    changes = defaultdict(Counter)
    changes[start], changes[end] = Counter(), Counter()
    stage_ids, assessment_ids = [], []
    for row in members:
        if row['kind'] == 'sleep_assessment':
            assessment_ids.append(row['entity_id'])
            continue
        stage_ids.append(row['entity_id'])
        stage = json.loads(row['original_json'])['stage']
        if stage in ('unknown', 'no_data', 'in_bed'):
            continue
        changes[row['start']][stage] += 1
        changes[row['end']][stage] -= 1

    active, totals = Counter(), Counter()
    gap = conflict = asleep = awake = 0
    previous = start
    conflicts = []
    for time, delta in sorted(changes.items()):
        seconds = _seconds(previous, time)
        stages = {k for k, count in active.items() if count > 0}
        sleeping = stages - {'awake'}
        specific = sleeping - {'asleep_unspecified'}
        if not stages:
            gap += seconds
        elif len(specific) > 1 or (sleeping and 'awake' in stages):
            conflict += seconds
            conflicts.append([previous, time])
        if sleeping and 'awake' not in stages:
            asleep += seconds
            if len(specific) <= 1:
                totals[next(iter(specific or sleeping))] += seconds
        elif stages == {'awake'}:
            awake += seconds
        active.update(delta)
        previous = time

    complete = not gap and not conflict
    def observed(value):
        return value if value or complete else None

    total = original.total_sleep_seconds
    if total is None and complete:
        total = asleep
    payload = replace(original, stage_ids=tuple(stage_ids), assessment_ids=tuple(assessment_ids),
                      in_bed_seconds=duration if original.window_basis == 'in_bed' else original.in_bed_seconds,
                      observed_asleep_seconds=observed(asleep), observed_awake_seconds=observed(awake),
                      total_sleep_seconds=total, gap_seconds=gap, conflict_seconds=conflict,
                      coverage='conflict' if conflict else 'complete' if complete else 'partial',
                      stage_durations=StageDurations(**{k: observed(totals[k]) for k in vars(StageDurations())}))
    # Always start from source evidence, never the previously materialized summary.
    states = json.loads(window['lineage_json']).get('source_field_states', {})
    durations = {key: getattr(payload, key) for key in (
        'observed_asleep_seconds', 'observed_awake_seconds', 'in_bed_seconds', 'total_sleep_seconds')}
    durations.update({'stage_durations.' + key: value for key, value in vars(payload.stage_durations).items()})
    for key, value in durations.items():
        states[key] = 'present' if value is not None else states.get(key, 'not_reported')
    states['coverage'] = 'conflict' if conflict else 'present'
    return payload, states, dict(rule=RULE, conflicts=conflicts, total_basis=(
        'reported' if original.total_sleep_seconds is not None else 'coverage' if complete else 'not_reported'))


def _update(db, row, payload, states, derivation):
    lineage = json.loads(row['lineage_json'])
    lineage['sleep'] = derivation
    values = encode(payload), encode(states), encode(lineage)
    if values != (row['payload_json'], row['field_states_json'], row['lineage_json']):
        db.execute('''UPDATE unified_records SET payload_json=?,field_states_json=?,lineage_json=?,
            revision=revision+1 WHERE account_id=? AND entity_id=?''', (*values, row['account_id'], row['entity_id']))


_JOIN = '''SELECT i.*,u.lineage_json,u.payload_json,u.field_states_json
           FROM sleep_inputs i JOIN unified_records u USING(account_id,entity_id)
           WHERE i.account_id=? AND u.active=1 AND '''


def _recompute(db, owner, identity):
    window = db.execute(_JOIN + "i.entity_id=? AND i.kind='sleep'", (owner, identity)).fetchone()
    if window is None:
        return
    members = _bounded(db, _JOIN + 'i.parent_id=? ORDER BY i.entity_id', (owner, identity))
    payload, states, derivation = _summary(window, members)
    derivation['inputs'] = [dict(entity_id=r['entity_id'], **json.loads(r['lineage_json'])['evidence'])
                            for r in members]
    _update(db, window, payload, states, derivation)


def _nearby(db, window):
    params = window['account_id'], window['connection_id'], window['entity_id']
    ids = {r[0] for r in _bounded(db, '''SELECT entity_id FROM sleep_inputs WHERE
        account_id=? AND connection_id=? AND explicit_id=?''', params)}
    if window['native_source']:
        ids.update(r[0] for r in _bounded(db, '''SELECT entity_id FROM sleep_inputs WHERE
            account_id=? AND connection_id=? AND native_source=? AND kind='sleep_stage_interval'
            AND start>=? AND start<? AND end<=? AND explicit_id IS NULL''',
            (*params[:2], window['native_source'], window['start'], window['end'], window['end'])))
    return ids


def _assign(db, owner, identity, affected):
    row = db.execute(_JOIN + 'i.entity_id=?', (owner, identity)).fetchone()
    if not row:
        return
    parent = None
    if row['explicit_id']:
        parent = db.execute("""SELECT * FROM sleep_inputs WHERE account_id=? AND connection_id=?
            AND kind='sleep' AND entity_id=?""", (owner, row['connection_id'], row['explicit_id'])).fetchone()
        if parent and row['kind'] == 'sleep_stage_interval' and not (
                parent['start'] <= row['start'] and row['end'] <= parent['end']):
            parent = None
    elif row['native_source'] and row['kind'] == 'sleep_stage_interval':
        matches = db.execute("""SELECT * FROM sleep_inputs WHERE account_id=? AND connection_id=?
            AND native_source=? AND kind='sleep' AND start<=? AND end>=?
            AND json_extract(original_json,'$.window_basis')='in_bed' LIMIT 2""",
            (owner, row['connection_id'], row['native_source'], row['start'], row['end'])).fetchall()
        if len(matches) == 1:
            parent = matches[0]
    target = parent['entity_id'] if parent else None
    if row['parent_id'] != target:
        db.execute('UPDATE sleep_inputs SET parent_id=? WHERE account_id=? AND entity_id=?',
                   (target, owner, identity))
    affected.update(x for x in (row['parent_id'], target) if x)
    payload = decode_payload(row['kind'], json.loads(row['original_json']))
    if row['kind'] == 'sleep_stage_interval':
        payload = replace(payload, offset_seconds=_seconds(parent['start'], row['start']) if parent else None)
    _update(db, row, payload, json.loads(row['field_states_json']),
            dict(rule=RULE, sleep_id=target, explicit_id=row['explicit_id']))


def maintain(db, conn, current, outputs, ids):
    owner = conn.account_id
    affected, members = set(), set()
    for item in current.values():
        if item['entity_type'] not in KINDS:
            continue
        key = owner, item['entity_id']
        old = db.execute('SELECT * FROM sleep_inputs WHERE account_id=? AND entity_id=?', key).fetchone()
        if old:
            if old['kind'] == 'sleep':
                members.update(_nearby(db, old))
            elif old['parent_id']:
                affected.add(old['parent_id'])
            db.execute('DELETE FROM sleep_inputs WHERE account_id=? AND entity_id=?', key)

    # Keep legacy episode-relative offsets only when the episode supplies their origin.
    episodes = [item for item in outputs if item.entity_type == 'sleep_episode']
    for output in outputs:
        if output.entity_type not in KINDS:
            continue
        if not (output.native_source or output.sleep_id):
            if output.entity_type == 'sleep_assessment':
                continue
            if output.entity_type == 'sleep_stage_interval':
                if not output.start:
                    continue
                if (len(episodes) == 1 and episodes[0].start
                        and output.payload.offset_seconds == _seconds(episodes[0].start, output.start)):
                    continue
                # Absolute stages without a source still need _assign to clear stale offsets.
        identity = ids[output.key]
        if output.sleep_id and not db.execute("""SELECT 1 FROM unified_records JOIN channel_records
            USING(account_id,channel_record_id) WHERE account_id=? AND connection_id=?
            AND entity_id=? AND entity_type='sleep'""", (owner, conn.connection_id, output.sleep_id)).fetchone():
            raise HealthError('CANDIDATE_SCOPE', 'Invalid sleep parent')
        db.execute('''INSERT INTO sleep_inputs SELECT account_id,?,entity_id,?,entity_type,start,end,?,NULL,
            payload_json FROM unified_records WHERE account_id=? AND entity_id=?''',
            (conn.connection_id, output.native_source, output.sleep_id, owner, identity))
        if output.entity_type == 'sleep':
            affected.add(identity)
            window = db.execute('SELECT * FROM sleep_inputs WHERE account_id=? AND entity_id=?',
                                (owner, identity)).fetchone()
            members.update(_nearby(db, window))
        else:
            members.add(identity)
    for identity in members:
        _assign(db, owner, identity, affected)
    for identity in affected:
        _recompute(db, owner, identity)


def rebuild(db, owner):
    windows = set()
    for row in db.execute('SELECT entity_id,kind FROM sleep_inputs WHERE account_id=?', (owner,)):
        if row['kind'] == 'sleep':
            windows.add(row['entity_id'])
        else:
            _assign(db, owner, row['entity_id'], windows)
    for identity in windows:
        _recompute(db, owner, identity)
