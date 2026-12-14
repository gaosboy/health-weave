from ...language.models import AnalysisResult


class SummaryAnalyzer:
    contract_version = '1'
    analyzer_id = 'summary'
    version = '2'

    def run(self, request, queries):
        snapshot = queries.query(request)
        values = [record.payload.value for record in snapshot.records if getattr(record.payload, 'metric', getattr(record.payload, 'metric_id', None)) == 'step_count']
        return AnalysisResult(snapshot.account_id, queries.actor_account_id, self.analyzer_id, self.version,
                              snapshot.data_revision, snapshot.coverage_revision,
                              {'count': len(values), 'mean_steps': sum(values) / len(values) if values else None,
                               'min_steps': min(values) if values else None, 'max_steps': max(values) if values else None,
                               'synthetic': all(getattr(record.payload, 'method', None) == 'synthetic' for record in snapshot.records),
                               'pending_batches': snapshot.coverage['pending_batches']}, request.window)
