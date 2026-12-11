"""Contracts between channel integrators and the persistence framework."""
from dataclasses import dataclass
from typing import Literal, Protocol

from .channel import ChannelRevision
from .health.entities import Projection
from .models import HealthError, safe_id


@dataclass(frozen=True)
class IntegrationResult:
    rule: str
    rule_version: str
    outputs: tuple[Projection, ...]
    disposition: Literal['mapped', 'channel_only', 'deleted'] = 'mapped'

    def __post_init__(self):
        safe_id(self.rule)
        safe_id(self.rule_version)
        if (self.disposition not in ('mapped', 'channel_only', 'deleted')
                or not isinstance(self.outputs, tuple)
                or bool(self.outputs) != (self.disposition == 'mapped')
                or len(self.outputs) > 4096
                or not all(isinstance(item, Projection) for item in self.outputs)):
            raise HealthError('INVALID_INTEGRATION', 'Invalid channel integrator result')


class IntegrationContext(Protocol):
    """Read-only associated records scoped to the current owner and connection."""

    def related_by_channel_record(self, channel_record_id: str, *, limit: int = 100,
                                  cursor: str | None = None, include_inactive: bool = False) -> dict: ...

    def related_by_entity(self, entity_id: str, *, limit: int = 100,
                          cursor: str | None = None, include_inactive: bool = False) -> dict: ...


class ChannelIntegrator(Protocol):
    contract_version: str
    source: str
    version: str

    def integrate(self, revision: ChannelRevision, context: IntegrationContext) -> IntegrationResult: ...
