"""Explicit adapter-side factories. No discovery or installation in Engine."""
from .link.apple_health import AppleHealthLink
from .integration.apple_health import AppleHealthIntegrator
from .link.demo import DemoLink
from .link.oura import OuraLink
from .merge.observation import ObservationMerge
from .integration.oura import OuraIntegrator
from ..language.models import HealthError, safe_id
from ..language.interfaces import validate_component


def load_adapters(paths, archive, *, link_factories=None, merge_factories=None, integrator_factories=None):
    factories = link_factories if link_factories is not None else (
        lambda p, a: DemoLink(p, a), lambda p, a: DemoLink(p, a, source='demo-secondary'), OuraLink, AppleHealthLink)
    links = {}
    for factory in factories:
        link = factory(paths, archive)
        validate_component(link, 'source', ('describe', 'bind'))
        if link.describe().get('channel_model'):
            validate_component(link, 'source', ('collect', 'channel_store'))
        else:
            validate_component(link, 'source', ('fetch', 'normalize'))
        if link.describe().get('oauth'):
            validate_component(link, 'source', ('prepare', 'complete', 'recover', 'cancel', 'status', 'confirm'))
        if link.source in links:
            raise HealthError('DUPLICATE_COMPONENT', 'Duplicate source adapter')
        links[link.source] = link
    merges = {'observation': ObservationMerge()} if merge_factories is None else {entity: factory() for entity, factory in merge_factories.items()}
    for merge in merges.values():
        validate_component(merge, 'adapter_id', ('merge',))
    channels = {source for source, link in links.items() if link.describe().get('channel_model')}
    if integrator_factories is None:
        integrator_factories = tuple(cls for cls in (OuraIntegrator, AppleHealthIntegrator) if cls.source in channels)
    integrators = {}
    for factory in integrator_factories:
        integrator = factory()
        validate_component(integrator, 'source', ('integrate',))
        safe_id(integrator.version)
        if integrator.source not in channels or integrator.source in integrators:
            raise HealthError('INTEGRATOR_CONFIGURATION', 'Register exactly one integrator per channel')
        integrators[integrator.source] = integrator
    if integrators.keys() != channels:
        raise HealthError('INTEGRATOR_CONFIGURATION', 'An enabled channel is missing its integrator')
    return links, merges, integrators
