from typing import Iterable, Protocol
from .models import AnalysisRequest, AnalysisResult, ArchivedBatch, Candidate, Connection, HealthError, MergeInput, MergeResult, QueryResult, TimeRange, safe_id

CONTRACT_VERSION = '1'


def validate_component(component, identity_field, methods):
    """Validate an already constructed trusted component; never loads code."""
    if (getattr(component, 'contract_version', None) != CONTRACT_VERSION
            or not isinstance(getattr(component, 'version', None), str)
            or not component.version
            or any(not callable(getattr(component, name, None)) for name in methods)):
        raise HealthError('CONTRACT_INCOMPATIBLE', 'Component version or required methods do not satisfy the Language contract')
    safe_id(getattr(component, identity_field, None))


class KeyStore(Protocol):
    def get(self, connection_id: str, *, create: bool = False) -> bytes: ...


class SourceAdapter(Protocol):
    contract_version: str
    source: str
    version: str
    def describe(self) -> dict: ...
    def bind(self, connection: Connection) -> None: ...
    def fetch(self, connection: Connection, window: TimeRange) -> Iterable[ArchivedBatch]: ...
    def normalize(self, connection: Connection, batch: ArchivedBatch) -> tuple[Candidate, ...]: ...


class MergeAdapter(Protocol):
    contract_version: str
    adapter_id: str
    version: str
    def merge(self, request: MergeInput) -> MergeResult: ...


class HealthQueries(Protocol):
    actor_account_id: str
    def query(self, request: AnalysisRequest) -> QueryResult: ...


class Analyzer(Protocol):
    contract_version: str
    analyzer_id: str
    version: str
    def run(self, request: AnalysisRequest, queries: HealthQueries) -> AnalysisResult: ...


class ReportRenderer(Protocol):
    contract_version: str
    renderer_id: str
    version: str
    def render(self, result: AnalysisResult) -> bytes: ...


class AuthorizationAdapter(Protocol):
    """Optional Link capability; credential inputs and raw responses remain private."""
    contract_version: str
    version: str
    def prepare(self, actor: str, owner: str, **application) -> dict: ...
    def complete(self, actor: str, owner: str, session_id: str, **callback) -> Connection: ...
    def recover(self, actor: str, owner: str) -> Iterable[dict]: ...
    def confirm(self, connection: Connection) -> None: ...
    def cancel(self, actor: str, owner: str, session_id: str) -> None: ...
    def status(self, owner: str) -> list[dict]: ...


class ChannelSourceAdapter(Protocol):
    """Channel payloads stay private. describe()['progress_events'] opts into progress.

    Engine supplies the optional progress keyword only to adapters advertising it.
    """
    contract_version: str
    source: str
    version: str
    mapper_version: str
    def describe(self) -> dict: ...
    def channel_store(self): ...
    def collect(self, connection: Connection, resource: str, start: str, end: str,
                kind: str, timezone: str, operation_id: str, commit_guard, *, progress=None) -> Iterable[dict]: ...
    def map_revision(self, revision) -> tuple: ...
