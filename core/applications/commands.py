"""Application commands use public operations and locally loaded components."""
from .plugins import load_applications
from .common.output import publish
from ..language.models import AnalysisRequest, HealthError, TimeRange, document, safe_id
from ..language.policies import IntegrationPolicy


class SnapshotQueries:
    def __init__(self, snapshot, request, actor_account_id):
        self.snapshot, self.request, self.actor_account_id = snapshot, request, actor_account_id

    def query(self, request):
        if request != self.request:
            raise HealthError('QUERY_SCOPE', 'Analyzer cannot change the owner or declared data range')
        return self.snapshot


def run_analysis(ops, paths, *, account_id='self', start, end, analyzer_id='summary', renderer_id='html', components=None):
    safe_id(analyzer_id)
    safe_id(renderer_id)
    analyzers, renderers = components or load_applications()
    if analyzer_id not in analyzers or renderer_id not in renderers:
        raise HealthError('APPLICATION_UNAVAILABLE', 'Requested analysis or report component is not enabled')
    snapshot = ops.health.query(account_id=account_id, start=start, end=end)
    request = AnalysisRequest(snapshot.account_id, TimeRange(start, end))
    context = SnapshotQueries(snapshot, request, ops.context.actor_account_id)
    analysis = analyzers[analyzer_id].run(request, context)
    if (analysis.account_id, analysis.actor_account_id, analysis.data_revision, analysis.coverage_revision, analysis.window) != (snapshot.account_id, context.actor_account_id, snapshot.data_revision, snapshot.coverage_revision, request.window):
        raise HealthError('INVALID_ANALYSIS', 'Analysis metadata does not match its fixed input context')
    renderer = renderers[renderer_id]
    return publish(paths, ops, analysis, renderer.render(analysis), renderer_id, renderer.version)


def handle_request(ops, paths, request):
    try:
        if not isinstance(request, dict) or not isinstance(request.get('operation'), str) or not isinstance(request.get('params', {}), dict):
            raise HealthError('INVALID_REQUEST', 'Expected operation and a parameters object')
        name, params = request['operation'], request.get('params', {})
        commands = {'accounts.create': ops.accounts.create, 'accounts.list': ops.accounts.list,
                    'connections.connect': ops.connections.connect, 'connections.list': ops.connections.list,
                    'sources.list': ops.sources, 'sync.run': ops.sync.run, 'sync.recover': ops.sync.recover,
                    'health.profile': ops.health.profile, 'health.query': ops.health.query,
                    'devices.query': ops.devices.query, 'health.explain': ops.health.explain,
                    'integration.related': ops.integration.related, 'integration.reintegrate': ops.integration.reintegrate,
                    'data.purge_connection': ops.data.purge_connection, 'jobs.get': ops.job}
        if name == 'analysis.run':
            result = run_analysis(ops, paths, **params)
        elif name == 'integration.rebuild':
            params = dict(params)
            if isinstance(params.get('policy'), dict):
                policy = dict(params['policy'])
                policy['sources'] = tuple(policy.get('sources', ()))
                params['policy'] = IntegrationPolicy(**policy)
            result = ops.integration.rebuild(**params)
        elif name in commands:
            result = commands[name](**params)
        else:
            raise HealthError('OPERATION_UNKNOWN', 'Unknown public operation')
        return {'ok': True, 'result': document(result)}
    except HealthError as error:
        return {'ok': False, 'error': error.to_dict()}
    except (TypeError, ValueError):
        return {'ok': False, 'error': HealthError('INVALID_REQUEST', 'Parameters do not satisfy the operation contract').to_dict()}
    except Exception:
        return {'ok': False, 'error': HealthError('APPLICATION_FAILED', 'Application execution failed; no private details logged').to_dict()}
