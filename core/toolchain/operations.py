"""Public caller-bound operations; applications do not reach Engine internals."""
from dataclasses import dataclass
from ..engine.sync import SyncService
from ..engine.channel_sync import ChannelSyncService
from ..language.models import TimeRange


@dataclass
class AccountOperations:
    engine: object
    context: object
    def initialize(self, *, default_account_id=None):
        return self.engine.initialize_account(default_account_id)
    def default(self):
        return self.engine.default_account()
    def initialization_options(self):
        return self.engine.initialization_options()
    def create(self, display_name):
        return self.engine.create_account(self.context, display_name)
    def list(self):
        return self.engine.list_accounts(self.context)


@dataclass
class ConnectionOperations:
    engine: object
    context: object
    def connect(self, source, *, account_id='self', external_account_ref=None):
        return self.engine.connect(self.context, source, account_id, external_account_ref)
    def list(self, *, account_id='self'):
        return self.engine.connections(self.context, account_id)


@dataclass
class AuthorizationOperations:
    engine: object
    context: object
    def application_secret_matches(self, source, *, client_id, client_secret):
        return self.engine.authorization_application_secret_matches(self.context, source, client_id, client_secret)
    def diagnose_application(self, source, *, client_id):
        return self.engine.authorization_diagnose_application(self.context, source, client_id)
    def applications(self, source):
        return self.engine.authorization_applications(self.context, source)
    def prepare(self, source, *, account_id='self', **application):
        return self.engine.authorization_prepare(self.context, source, account_id, **application)
    def complete(self, source, session_id, *, account_id='self', **callback):
        return self.engine.authorization_complete(self.context, source, session_id, account_id, **callback)
    def recover(self, source, *, account_id='self'):
        return self.engine.authorization_recover(self.context, source, account_id)
    def cancel(self, source, session_id, *, account_id='self'):
        return self.engine.authorization_cancel(self.context, source, session_id, account_id)
    def status(self, source, *, account_id='self'):
        return self.engine.authorization_status(self.context, source, account_id)


@dataclass
class HealthOperations:
    engine: object
    context: object
    def query(self, *, account_id='self', entity='observation', start=None, end=None, limit=1000, cursor=None):
        if entity != 'observation' or any(link.describe().get('channel_model') for link in self.engine.links.values()) and any(c.source in self.engine.links and self.engine.links[c.source].describe().get('channel_model') for c in self.engine.connections(self.context, account_id)):
            from ..engine.channel_sync import ChannelSyncService
            return ChannelSyncService(self.engine).query(self.context, account_id, entity, start, end, limit, cursor)
        window = TimeRange(start, end) if start is not None or end is not None else None
        return self.engine.query(self.context, account_id, window, entity)

    def profile(self, *, account_id='self'):
        from ..engine.profile import read_profile
        return read_profile(self.engine, self.context, account_id)

    def explain(self, entity_id, *, account_id='self'):
        return self.engine.explain(self.context, entity_id, account_id)


@dataclass
class DeviceOperations:
    engine: object
    context: object
    def query(self, *, account_id='self', entity='all', start=None, end=None, limit=1000, cursor=None):
        from ..engine.channel_sync import ChannelSyncService
        return ChannelSyncService(self.engine).query(self.context, account_id, entity, start, end, limit, cursor, devices=True)


@dataclass
class SyncOperations:
    service: object
    context: object
    def run(self, **kwargs):
        return self.service.run(self.context, **kwargs)
    def recover(self, *, account_id='self'):
        return self.service.recover(self.context, account_id)


@dataclass
class IntegrationOperations:
    service: object
    context: object
    def rebuild(self, *, account_id='self', policy=None):
        return self.service.rebuild(self.context, account_id, policy)

    def related(self, *, account_id='self', channel_record_id=None, entity_id=None,
                limit=100, cursor=None, include_inactive=False):
        return ChannelSyncService(self.service.engine).related(
            self.context, account_id, channel_record_id=channel_record_id, entity_id=entity_id,
            limit=limit, cursor=cursor, include_inactive=include_inactive)

    def reintegrate(self, *, account_id='self', connection_id=None, source=None, items=None):
        return ChannelSyncService(self.service.engine).reintegrate(
            self.context, account_id=account_id, connection_id=connection_id, source=source, items=items)


@dataclass
class DataOperations:
    service: object
    context: object
    def purge_connection(self, connection_id, *, account_id='self'):
        return self.service.purge_connection(self.context, connection_id, account_id)


class Operations:
    def __init__(self, engine, context):
        self.context = context
        self.accounts = AccountOperations(engine, context)
        self.connections = ConnectionOperations(engine, context)
        self.authorization = AuthorizationOperations(engine, context)
        self.health = HealthOperations(engine, context)
        self.devices = DeviceOperations(engine, context)
        service = SyncService(engine)
        self.sync = SyncOperations(service, context)
        self.integration = IntegrationOperations(service, context)
        self.data = DataOperations(service, context)
        self._engine = engine

    def serve_receiver(self, source, **options):
        from ..engine.push import Receiver
        return Receiver(self._engine, self.context, source).serve(**options)

    def sources(self):
        return [{**link.describe(), **(
            {'integrator_version': self._engine.integrators[source].version}
            if source in self._engine.integrators else {})}
            for source, link in self._engine.links.items()]

    def job(self, operation_id):
        return self._engine.job(self.context, operation_id)
