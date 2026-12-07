"""Explicit adapter-side factories. No discovery or installation in Engine."""
from .link.demo import DemoLink
from .link.oura import OuraLink
from .merge.observation import ObservationMerge
from ..language.models import HealthError
from ..language.interfaces import validate_component


def load_adapters(paths, archive, *, link_factories=None, merge_factories=None):
    factories = link_factories if link_factories is not None else (
        lambda p, a: DemoLink(p, a), lambda p, a: DemoLink(p, a, source='demo-secondary'), OuraLink)
    links = {}
    for factory in factories:
        link = factory(paths, archive)
        validate_component(link, 'source', ('describe', 'bind', 'fetch', 'normalize'))
        if link.describe().get('oauth'):
            validate_component(link, 'source', ('prepare', 'complete', 'recover', 'cancel', 'status', 'confirm'))
        if link.source in links:
            raise HealthError('DUPLICATE_COMPONENT', 'Duplicate source adapter')
        links[link.source] = link
    merges = {'observation': ObservationMerge()} if merge_factories is None else {entity: factory() for entity, factory in merge_factories.items()}
    for merge in merges.values():
        validate_component(merge, 'adapter_id', ('merge',))
    return links, merges
