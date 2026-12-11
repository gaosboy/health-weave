from dataclasses import dataclass
from .config import RuntimePaths
from .infrastructure.archive import ArchiveStore
from .infrastructure.files import writer_lock
from .infrastructure.keys import SystemKeyStore, DemoFileKeyStore
from .infrastructure.output_roots import remember_output_root
from .engine.storage.repository import Repository
from .engine.service import Engine
from .adapters.plugins import load_adapters
from .language.models import RequestContext
from .toolchain.operations import Operations


@dataclass
class Runtime:
    paths: RuntimePaths
    repository: Repository
    archive: ArchiveStore
    engine: Engine

    def operations(self, actor_account_id=None, *, client='python'):
        return Operations(self.engine, RequestContext(actor_account_id, client) if actor_account_id else None)


def bootstrap(root=None, *, output_dir=None, key_store=None, demo_keys=False, link_factories=None,
              merge_factories=None, integrator_factories=None):
    paths = RuntimePaths.resolve(root, output_dir=output_dir)
    keys = key_store or (DemoFileKeyStore(paths.data / 'demo-keys') if demo_keys else SystemKeyStore(paths.root))
    archive = ArchiveStore(paths, keys)
    links, merges, integrators = load_adapters(
        paths, archive, link_factories=link_factories, merge_factories=merge_factories,
        integrator_factories=integrator_factories)
    with writer_lock(paths):
        repository = Repository(paths)
        remember_output_root(paths)
    return Runtime(paths, repository, archive, Engine(paths, repository, archive, links, merges, integrators))
