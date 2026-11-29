"""Key storage is injected; the file implementation is synthetic-demo only."""
from cryptography.fernet import Fernet
from .files import atomic_write, private_directory
from ..language.models import HealthError, safe_id


class SystemKeyStore:
    demo_only = False

    def __init__(self, namespace):
        self.namespace = str(namespace)

    def get(self, connection_id, *, create=False):
        name = self.namespace + ':' + safe_id(connection_id)
        try:
            import keyring
            value = keyring.get_password('health-weave', name)
            if value is None and create:
                value = Fernet.generate_key().decode()
                keyring.set_password('health-weave', name, value)
        except Exception:
            raise HealthError('KEY_UNAVAILABLE', 'System keyring is unavailable') from None
        if value is None:
            raise HealthError('KEY_UNAVAILABLE', 'Archive key is unavailable; restore the original key')
        return value.encode()


class DemoFileKeyStore:
    """Only for synthetic demo sources. Keys share the disk with demo ciphertext."""
    demo_only = True

    def __init__(self, directory):
        self.directory = directory

    def get(self, connection_id, *, create=False):
        path = self.directory / safe_id(connection_id)
        if not path.exists():
            if not create:
                raise HealthError('KEY_UNAVAILABLE', 'Archive key is unavailable; restore the original key')
            private_directory(self.directory)
            atomic_write(path, Fernet.generate_key())
        return path.read_bytes()
