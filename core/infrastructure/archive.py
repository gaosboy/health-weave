import base64
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import uuid
from cryptography.fernet import Fernet, InvalidToken
from .files import atomic_write
from ..language.models import ArchivedBatch, HealthError, now, safe_id


class ArchiveStore:
    def __init__(self, paths, keys):
        self.paths, self.keys = paths, keys

    def _directory(self, connection):
        return self.paths.data / 'archive' / safe_id(connection.source) / safe_id(connection.connection_id)

    def evidence_paths(self, connection):
        """Stream directory entries without glob's eager filename snapshot."""
        try:
            entries = os.scandir(self._directory(connection))
        except FileNotFoundError:
            return
        except OSError:
            raise HealthError('ARCHIVE_UNAVAILABLE', 'Archive directory cannot be read', retryable=True) from None
        with entries:
            for entry in entries:
                if entry.name.endswith('.enc'):
                    yield Path(entry.path)

    def has_evidence(self, connection):
        paths = self.evidence_paths(connection)
        try:
            return next(paths, None) is not None
        finally:
            paths.close()

    def write(self, connection, payload, context=None):
        if getattr(self.keys, 'demo_only', False) and connection.source not in ('demo', 'demo-secondary'):
            raise HealthError('DEMO_ONLY', 'Demo file keys only support built-in synthetic sources')
        directory = self._directory(connection)
        # A sequenced channel acquisition allocates its key before the request,
        # so it neither scans old evidence nor recreates a lost in-flight key.
        # Unsequenced callers may initialize only when no prior evidence exists.
        create = False if context is not None and 'acquisition_sequence' in context else not self.has_evidence(connection)
        key = self.keys.get(connection.connection_id, create=create)
        batch = ArchivedBatch(str(uuid.uuid4()), connection.account_id, connection.connection_id, connection.source, hashlib.sha256(payload).hexdigest(), now())
        envelope = {'batch': asdict(batch), 'payload': base64.b64encode(payload).decode()}
        if context is not None:
            envelope['context'] = context
        token = Fernet(key).encrypt(json.dumps(envelope, sort_keys=True).encode())
        try:
            atomic_write(directory / (batch.archive_id + '.enc'), token)
        except OSError:
            raise HealthError('ARCHIVE_UNAVAILABLE', 'Archive could not be persisted', retryable=True) from None
        return batch

    def _decode_full(self, path, connection):
        key = self.keys.get(connection.connection_id)
        try:
            envelope = json.loads(Fernet(key).decrypt(path.read_bytes()))
            batch = ArchivedBatch(**envelope['batch'])
            payload = base64.b64decode(envelope['payload'], validate=True)
            if batch.account_id != connection.account_id or batch.connection_id != connection.connection_id or batch.source != connection.source:
                raise HealthError('EVIDENCE_MISMATCH', 'Archive belongs to a different owner or connection')
            if batch.archive_id != path.stem or hashlib.sha256(payload).hexdigest() != batch.payload_hash:
                raise ValueError()
            return batch, payload, envelope.get('context', {})
        except (InvalidToken, ValueError, TypeError, KeyError, OSError):
            raise HealthError('ARCHIVE_INVALID', 'Archive is missing or fails integrity validation') from None

    def read_evidence(self, batch, connection):
        """Authenticate the stored response and its acquisition context together."""
        if (batch.account_id, batch.connection_id, batch.source) != (connection.account_id, connection.connection_id, connection.source):
            raise HealthError('EVIDENCE_MISMATCH', 'Archive reference belongs to a different owner or connection')
        actual, payload, context = self._decode_full(
            self._directory(connection) / (safe_id(batch.archive_id) + '.enc'), connection)
        if actual != batch:
            raise HealthError('ARCHIVE_INVALID', 'Archive metadata does not match the stored evidence')
        return payload, context

    def context(self, batch, connection):
        return self.read_evidence(batch, connection)[1]

    def read(self, batch, connection):
        return self.read_evidence(batch, connection)[0]

    def batches(self, connection):
        batches = []
        for item in self.scan(connection):
            if isinstance(item, HealthError):
                raise item
            batches.append(item)
        return sorted(batches, key=lambda b: (b.fetched_at, b.archive_id))

    def scan(self, connection):
        """Yield independent archive references or safe integrity errors."""
        for evidence in self.scan_evidence(connection):
            yield evidence if isinstance(evidence, HealthError) else evidence[0]

    def scan_evidence(self, connection):
        """Yield authenticated references, response bytes and context one page at a time."""
        for path in self.evidence_paths(connection):
            try:
                yield self._decode_full(path, connection)
            except HealthError as error:
                yield error
