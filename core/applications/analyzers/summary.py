from ...language.models import AnalysisResult


class SummaryAnalyzer:
    contract_version = '1'
    analyzer_id = 'summary'
    version = '1'

    def run(self, request, queries):
        snapshot = queries.query(request)
        values = [record.payload.value for record in snapshot.records if getattr(record.payload, 'metric', getattr(record.payload, 'metric_id', None)) == 'resting_heart_rate']
        return AnalysisResult(snapshot.account_id, queries.actor_account_id, self.analyzer_id, self.version,
                              snapshot.data_revision, snapshot.coverage_revision,
                              {'count': len(values), 'mean_bpm': sum(values) / len(values) if values else None,
                               'min_bpm': min(values) if values else None, 'max_bpm': max(values) if values else None,
                               'synthetic': all(record.payload.method == 'synthetic' for record in snapshot.records),
                               'pending_batches': snapshot.coverage['pending_batches']}, request.window)
