import tempfile
import unittest
from pathlib import Path

from health_app.config import RuntimePaths
from health_app.infrastructure.archive import ArchiveStore
from health_app.infrastructure.keys import DemoFileKeyStore
from health_app.language.models import Connection, HealthError


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths = RuntimePaths.resolve(self.tmp.name)
        self.keys = DemoFileKeyStore(self.paths.data / 'demo-keys')
        self.store = ArchiveStore(self.paths, self.keys)
        self.connection = Connection('conn-one', 'owner-one', 'demo', 'demo-account')

    def test_raw_response_is_encrypted_persisted_and_reconstructed(self):
        batch = self.store.write(self.connection, b'{"value":61,"unknown":"evidence"}')
        file = next((self.paths.data / 'archive').rglob('*.enc'))
        self.assertNotIn(b'evidence', file.read_bytes())
        self.assertEqual(self.store.read(batch, self.connection), b'{"value":61,"unknown":"evidence"}')
        self.assertEqual(self.store.batches(self.connection), [batch])
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)

    def test_wrong_owner_and_corrupted_archive_cannot_be_consumed(self):
        batch = self.store.write(self.connection, b'{}')
        wrong = Connection('conn-one', 'owner-two', 'demo', 'demo-account')
        with self.assertRaises(HealthError) as error:
            self.store.read(batch, wrong)
        self.assertEqual(error.exception.code, 'EVIDENCE_MISMATCH')
        file = next((self.paths.data / 'archive').rglob('*.enc'))
        file.write_bytes(file.read_bytes()[:-8] + b'corrupt!')
        with self.assertRaises(HealthError) as error:
            self.store.read(batch, self.connection)
        self.assertEqual(error.exception.code, 'ARCHIVE_INVALID')

    def test_missing_key_is_not_silently_replaced(self):
        batch = self.store.write(self.connection, b'{}')
        next((self.paths.data / 'demo-keys').iterdir()).unlink()
        with self.assertRaises(HealthError) as error:
            self.store.read(batch, self.connection)
        self.assertEqual(error.exception.code, 'KEY_UNAVAILABLE')
        self.assertEqual(list((self.paths.data / 'demo-keys').iterdir()), [])

    def test_demo_key_store_cannot_protect_a_real_platform_connection(self):
        connection = Connection('conn-real', 'owner-one', 'oura', 'private-ref')
        with self.assertRaises(HealthError) as error:
            self.store.write(connection, b'{}')
        self.assertEqual(error.exception.code, 'DEMO_ONLY')

    def test_default_key_store_uses_system_port_without_file_fallback(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from health_app.bootstrap import bootstrap
        from health_app.infrastructure.keys import SystemKeyStore
        values = {}
        backend = SimpleNamespace(get_password=lambda service, name: values.get((service, name)),
                                  set_password=lambda service, name, value: values.__setitem__((service, name), value))
        with patch.dict('sys.modules', {'keyring': backend}):
            runtime = bootstrap(self.paths.root)
            self.assertIsInstance(runtime.archive.keys, SystemKeyStore)
            batch = runtime.archive.write(self.connection, b'{}')
            self.assertEqual(runtime.archive.read(batch, self.connection), b'{}')
            self.assertEqual(len(values), 1)
            self.assertFalse((self.paths.data / 'demo-keys').exists())
            values.clear()
            with self.assertRaises(HealthError) as error:
                runtime.archive.read(batch, self.connection)
            self.assertEqual(error.exception.code, 'KEY_UNAVAILABLE')
            self.assertEqual(values, {})

    def test_system_keyring_failure_is_safe_and_does_not_fallback(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from health_app.infrastructure.keys import SystemKeyStore
        def unavailable(*args):
            raise RuntimeError('private backend detail')
        with patch.dict('sys.modules', {'keyring': SimpleNamespace(get_password=unavailable)}):
            with self.assertRaises(HealthError) as error:
                SystemKeyStore(self.paths.root).get('conn-one', create=True)
        self.assertEqual(error.exception.code, 'KEY_UNAVAILABLE')
        self.assertNotIn('private', str(error.exception))
        self.assertFalse((self.paths.data / 'demo-keys').exists())
