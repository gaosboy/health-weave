import hashlib
import json
from ...language.models import MergeResult, MergedObservation


class ObservationMerge:
    contract_version = '1'
    adapter_id = 'observation-selection'
    version = '1'

    def merge(self, request):
        groups = {}
        for candidate in request.candidates:
            if candidate.deleted:
                continue
            obs = candidate.observation
            group = hashlib.sha256(json.dumps(obs.semantic_key).encode()).hexdigest()
            groups.setdefault(group, []).append(candidate)
        records = []
        for group, candidates in sorted(groups.items()):
            def priority(c):
                sources = request.policy.sources
                return (sources.index(c.source) if c.source in sources else len(sources), c.source, c.connection_id, c.upstream_id)
            members = tuple(sorted(candidates, key=priority))
            records.append(MergedObservation(group, members[0], members, 'source_priority' if request.policy.sources else 'stable_source_order'))
        return MergeResult(request.account_id, tuple(records), self.adapter_id, self.version)
