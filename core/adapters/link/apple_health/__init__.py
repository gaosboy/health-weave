from ....language.models import HealthError
from .store import Store


class AppleHealthLink:
    source = 'apple_health'
    contract_version = '1'
    version = '1.0'

    def __init__(self, paths, archive):
        self.paths, self.archive = paths, archive
        self._store = None

    def describe(self):
        return dict(source=self.source, version=self.version, channel_model=True, push=True,
                    channel_schema='apple-health-1', api_version='1', synthetic=False, oauth=False)

    def channel_store(self):
        if self._store is None:
            self._store = Store(self.paths, self.archive)
        return self._store

    def check_binding(self, conn):
        with self.channel_store().db(conn):
            pass

    def bind(self, connection):
        raise HealthError('PAIRING_REQUIRED', 'Use apple-health serve to pair a connection')

    def collect(self, *args, **options):
        raise HealthError('PUSH_ONLY', 'Use apple-health serve to receive uploads')

    def serve(self, receiver, **options):
        from .http import serve
        self.channel_store()
        serve(receiver, **options)
