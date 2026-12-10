"""Bounded synchronization metadata; observers never receive health or credentials."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class SyncProgress:
    phase: str
    resource: str | None = None
    start: str | None = None
    end: str | None = None
    kind: str | None = None
    timezone: str | None = None
    page: int | None = None
    attempt: int | None = None
    http_status: int | None = None
    received: int | None = None
    new_revisions: int | None = None
    bytes_received: int | None = None
    elapsed_seconds: float | None = None
    retry_after: float | None = None
    error_code: str | None = None
    midpoint: str | None = None
    total: int | None = None
    pending: int | None = None
    collection_status: str | None = None
    integration_status: str | None = None


class ProgressSink:
    """Disable a broken observer without changing acquisition or commit results."""
    def __init__(self, callback: Callable[[SyncProgress], None] | None = None):
        self.callback = callback

    @classmethod
    def wrap(cls, callback=None):
        return callback if isinstance(callback, cls) else cls(callback)

    def __call__(self, event: SyncProgress):
        if self.callback is not None:
            try:
                self.callback(event)
            except Exception:
                self.callback = None

    def emit(self, phase: str, **metadata):
        if self.callback is not None:
            self(SyncProgress(phase, **metadata))
