"""Pure conservative identity matching and compatible candidate selection."""
from dataclasses import asdict, is_dataclass
import json


def _payload(candidate):
    payload = candidate['payload']
    return asdict(payload) if is_dataclass(payload) else payload


def compatible_group_key(candidate):
    payload = _payload(candidate)
    kind = candidate['entity_type']
    # Producer identity must be externally verified and identify the projected
    # child, not merely its parent object or similarity of date/value.
    origin = candidate.get('origin_identity')
    if is_dataclass(origin):
        origin = asdict(origin)
    identity = ('origin', json.dumps(origin, sort_keys=True)) if origin else (
        'channel', candidate['source'], candidate['connection_id'], candidate['upstream_id'])
    semantics = ()
    if kind in ('observation', 'signal_series'):
        semantics = tuple(payload.get(k) for k in ('metric', 'unit', 'method', 'aggregation', 'context'))
    elif kind in ('category_event', 'category_interval', 'sleep_stage_interval'):
        semantics = tuple(payload.get(k) for k in ('domain', 'method', 'source_stage'))
    return (candidate['account_id'], kind, *identity, None if origin else candidate['key'], semantics)


def select_group(candidates, policy=None):
    """Select a whole compatible consistency group; never sum overlapping data.

    Separate unknown-origin events remain separate groups. Callers can flag
    possible duplicates for review without pretending to establish identity.
    """
    if not candidates:
        return None
    group = compatible_group_key(candidates[0])
    if any(compatible_group_key(candidate) != group for candidate in candidates[1:]):
        raise ValueError('Cannot select incompatible entity candidates')
    sources = getattr(policy, 'sources', ()) if policy is not None else ()
    if isinstance(policy, dict):
        sources = policy.get('sources', ())
    def priority(candidate):
        source = candidate['source']
        return (sources.index(source) if source in sources else len(sources),
                source, candidate['connection_id'], candidate['upstream_id'],
                -candidate.get('acquisition_sequence', 0), -candidate.get('revision', 0))
    return min(candidates, key=priority)


class EntityMerge:
    contract_version = '1'
    adapter_id = 'entity-selection'
    version = '1'
    compatible_group_key = staticmethod(compatible_group_key)
    select_group = staticmethod(select_group)

    def merge(self, request):
        return select_group(request.candidates, request.policy)
