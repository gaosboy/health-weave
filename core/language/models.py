"""Runtime contracts. IDs are opaque safe components, never credentials."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import re
from typing import Any


class HealthError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code, self.retryable = code, retryable

    def to_dict(self):
        return {'code': self.code, 'message': str(self), 'retryable': self.retryable}


def safe_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value):
        raise HealthError('INVALID_ID', 'Identifier contains invalid characters')
    return value


def instant(value: str) -> str:
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if date.tzinfo is None or date.utcoffset() is None:
            raise ValueError()
        return date.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
    except (ValueError, TypeError, AttributeError):
        raise HealthError('INVALID_TIME', 'An ISO timestamp with timezone is required') from None


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def document(value: Any):
    if hasattr(value, '__dataclass_fields__'):
        return {k: document(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {k: document(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [document(v) for v in value]
    return value


@dataclass(frozen=True)
class TimeRange:
    start: str
    end: str

    def __post_init__(self):
        object.__setattr__(self, 'start', instant(self.start))
        object.__setattr__(self, 'end', instant(self.end))
        if datetime.fromisoformat(self.end.replace('Z', '+00:00')) <= datetime.fromisoformat(self.start.replace('Z', '+00:00')):
            raise HealthError('INVALID_RANGE', 'End must follow start')

    def contains(self, value: str) -> bool:
        point = datetime.fromisoformat(instant(value).replace('Z', '+00:00'))
        return datetime.fromisoformat(self.start.replace('Z', '+00:00')) <= point < datetime.fromisoformat(self.end.replace('Z', '+00:00'))


@dataclass(frozen=True)
class Account:
    account_id: str
    display_name: str
    status: str = 'active'


@dataclass(frozen=True)
class RequestContext:
    actor_account_id: str
    client: str = 'python'


@dataclass(frozen=True)
class Connection:
    connection_id: str
    account_id: str
    source: str
    adapter_account_ref: str
    status: str = 'active'

    def __post_init__(self):
        for value in [self.connection_id, self.account_id, self.source]:
            safe_id(value)


@dataclass(frozen=True)
class ArchivedBatch:
    archive_id: str
    account_id: str
    connection_id: str
    source: str
    payload_hash: str
    fetched_at: str


@dataclass(frozen=True)
class Candidate:
    account_id: str
    connection_id: str
    source: str
    upstream_id: str
    observation: Any
    evidence: ArchivedBatch
    source_revision: int = 1
    mapper_version: str = '1'
    deleted: bool = False

    @property
    def key(self):
        return (self.source, self.connection_id, self.upstream_id)


@dataclass(frozen=True)
class MergeInput:
    account_id: str
    candidates: tuple[Candidate, ...]
    policy: Any


@dataclass(frozen=True)
class MergedObservation:
    group_key: str
    selected: Candidate
    members: tuple[Candidate, ...]
    reason: str


@dataclass(frozen=True)
class MergeResult:
    account_id: str
    records: tuple[MergedObservation, ...]
    adapter_id: str
    adapter_version: str


@dataclass(frozen=True)
class HealthRecord:
    entity_id: str
    account_id: str
    revision: int
    payload: Any
    provenance: dict
    entity_type: str = 'observation'
    schema_version: str = '1'
    start: str | None = None
    end: str | None = None
    reporting_date: str | None = None
    field_states: dict | None = None
    processing_state: str = 'complete'


@dataclass(frozen=True)
class QueryResult:
    account_id: str
    data_revision: int
    coverage_revision: int
    records: tuple[HealthRecord, ...]
    coverage: dict


@dataclass(frozen=True)
class AnalysisRequest:
    account_id: str
    window: TimeRange


@dataclass(frozen=True)
class AnalysisResult:
    account_id: str
    actor_account_id: str
    analyzer_id: str
    analyzer_version: str
    data_revision: int
    coverage_revision: int
    values: dict
    window: TimeRange
