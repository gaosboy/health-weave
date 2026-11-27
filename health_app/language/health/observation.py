from dataclasses import dataclass
from datetime import datetime
import math
from ..models import HealthError, instant


@dataclass(frozen=True)
class Observation:
    metric_id: str
    value: float
    unit: str
    method: str
    start: str
    end: str | None = None

    @property
    def semantic_key(self):
        return (self.metric_id, self.unit, self.method, self.start, self.end)

    def __post_init__(self):
        if not isinstance(self.metric_id, str) or not isinstance(self.method, str) or not self.metric_id or not self.method:
            raise HealthError('INVALID_OBSERVATION', 'Metric and measurement method are required')
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)) or not math.isfinite(self.value) or self.value < 0:
            raise HealthError('INVALID_OBSERVATION', 'Observation requires a finite nonnegative number')
        units = {'resting_heart_rate': 'bpm', 'step_count': 'count'}
        if self.metric_id not in units or self.unit != units[self.metric_id]:
            raise HealthError('INVALID_OBSERVATION', 'Unknown metric or incompatible unit')
        object.__setattr__(self, 'start', instant(self.start))
        if self.end is not None:
            object.__setattr__(self, 'end', instant(self.end))
            if datetime.fromisoformat(self.end.replace('Z', '+00:00')) < datetime.fromisoformat(self.start.replace('Z', '+00:00')):
                raise HealthError('INVALID_OBSERVATION', 'Observation end precedes start')
