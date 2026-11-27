from dataclasses import dataclass
from .models import safe_id


@dataclass(frozen=True)
class IntegrationPolicy:
    sources: tuple[str, ...] = ()
    policy_id: str = 'default'
    version: int = 1

    def __post_init__(self):
        safe_id(self.policy_id)
        if self.version < 1 or len(set(self.sources)) != len(self.sources):
            from .models import HealthError
            raise HealthError('INVALID_POLICY', 'Policy version and unique source priorities are required')
