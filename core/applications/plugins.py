"""Only the application side chooses analysis and presentation components."""
from .analyzers.summary import SummaryAnalyzer
from .reports.html import HtmlReport
from ..language.models import HealthError
from ..language.interfaces import validate_component


def load_applications(*, analyzer_factories=None, renderer_factories=None):
    def instances(factories, field):
        result = {}
        for factory in factories:
            component = factory()
            validate_component(component, field, ('run',) if field == 'analyzer_id' else ('render',))
            key = getattr(component, field)
            if key in result:
                raise HealthError('DUPLICATE_COMPONENT', 'Duplicate application component')
            result[key] = component
        return result
    return (instances((SummaryAnalyzer,) if analyzer_factories is None else analyzer_factories, 'analyzer_id'),
            instances((HtmlReport,) if renderer_factories is None else renderer_factories, 'renderer_id'))
