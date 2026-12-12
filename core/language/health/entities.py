"""Validated, source-independent health payloads.

Dates and event intervals live on Projection/HealthRecord. A score's native system,
a measurement's method and aggregation, and a cycle's identity are never inferred
from similar labels. Signal payloads are bounded chunks, independently persisted
and related to their parent rather than embedded in an episode.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date, datetime
import math
import types
from typing import Union, get_args, get_origin, get_type_hints


FIELD_STATES = frozenset(('present', 'not_reported', 'explicit_null', 'not_authorized',
                          'not_supported', 'pending', 'unscorable', 'invalid',
                          'not_applicable', 'conflict'))
MAX_SIGNAL_SAMPLES = 256


def _matches(value, annotation):
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType):
        return any(_matches(value, option) for option in get_args(annotation))
    if origin is tuple:
        args = get_args(annotation)
        return isinstance(value, tuple) and all(_matches(item, args[0]) for item in value)
    if annotation is float:
        return not isinstance(value, bool) and isinstance(value, (float, int)) and math.isfinite(value)
    if annotation is int:
        return type(value) is int
    return isinstance(value, annotation)


class ValidatedPayload:
    def __post_init__(self):
        for name, annotation in get_type_hints(type(self)).items():
            if not _matches(getattr(self, name), annotation):
                raise ValueError(f'Invalid {type(self).__name__}.{name}')


def _nonnegative(*values):
    if any(value is not None and value < 0 for value in values):
        raise ValueError('Expected a nonnegative quantity')


# Canonical quantities, not platform score names. Signed metrics are deliberate.
METRIC_UNITS = {
    'heart_rate': 'bpm', 'resting_heart_rate': 'bpm', 'hrv': 'ms',
    'respiratory_rate': 'breaths/min', 'oxygen_saturation': 'ratio',
    'temperature_deviation': 'degC', 'temperature_trend_deviation': 'degC',
    'skin_temperature': 'degC', 'body_temperature': 'degC', 'body_mass': 'kg',
    'height': 'm', 'step_count': 'count', 'active_energy': 'kcal',
    'basal_energy': 'kcal', 'total_energy': 'kcal', 'distance': 'm',
    'equivalent_walking_distance': 'm', 'vo2_max': 'mL/kg/min',
    'cardiovascular_age': 'years', 'pulse_wave_velocity': 'm/s',
    'breathing_disturbance_index': 'index', 'motion_count': 'count',
    'metabolic_equivalent': 'MET', 'met_minutes': 'MET min',
}


@dataclass(frozen=True)
class Observation(ValidatedPayload):
    metric: str
    value: float
    unit: str
    method: str = 'source_unknown'
    aggregation: str = 'point'
    context: str | None = None
    relations: tuple[EntityRelation, ...] = ()

    def __post_init__(self):
        super().__post_init__()
        if METRIC_UNITS.get(self.metric) != self.unit or not self.method:
            raise ValueError('Unknown metric, unit or measurement method')
        if self.aggregation not in ('point', 'mean', 'minimum', 'maximum', 'interval_sum', 'cumulative'):
            raise ValueError('Invalid measurement aggregation')
        if self.metric not in ('temperature_deviation', 'temperature_trend_deviation', 'skin_temperature', 'body_temperature'):
            _nonnegative(self.value)
        if self.unit == 'ratio' and not 0 <= self.value <= 1:
            raise ValueError('Ratio outside [0, 1]')


@dataclass(frozen=True)
class Score(ValidatedPayload):
    system: str
    name: str
    value: float | None
    minimum: float = 0
    maximum: float = 100
    state: str = 'present'

    def __post_init__(self):
        super().__post_init__()
        if not self.system or not self.name or self.state not in FIELD_STATES or self.maximum < self.minimum:
            raise ValueError('Invalid native score semantics')
        if self.value is not None and (self.state != 'present' or not self.minimum <= self.value <= self.maximum):
            raise ValueError('Score value does not match its scale/state')
        if self.value is None and self.state == 'present':
            raise ValueError('Present score requires a value')


@dataclass(frozen=True)
class OriginIdentity(ValidatedPayload):
    """Verified producing-source identity of one projected semantic child."""
    source: str
    resource: str
    upstream_id: str
    child_key: str

    def __post_init__(self):
        super().__post_init__()
        if not all((self.source, self.resource, self.upstream_id, self.child_key)):
            raise ValueError('Origin identity requires every source identity field')


@dataclass(frozen=True)
class SourceReference(ValidatedPayload):
    source: str
    resource: str
    upstream_id: str
    child_key: str | None = None
    entity_id: str | None = None


@dataclass(frozen=True)
class EntityRelation(ValidatedPayload):
    relation: str
    target: SourceReference
    subject: SourceReference | None = None


@dataclass(frozen=True)
class HeartRate(ValidatedPayload):
    kind: str
    bpm: float | None = None
    minimum_bpm: float | None = None
    maximum_bpm: float | None = None
    mean_bpm: float | None = None
    median_bpm: float | None = None
    representative_bpm: float | None = None
    window_open: bool = False

    def __post_init__(self):
        super().__post_init__()
        low, high = self.minimum_bpm, self.maximum_bpm
        stats = (low, high, self.mean_bpm, self.median_bpm, self.representative_bpm)
        _nonnegative(self.bpm, *stats)
        has_stats = any(value is not None for value in stats)
        if self.kind in ('point', 'interval_value'):
            if self.bpm is None or has_stats or self.window_open:
                raise ValueError('Heart rate samples require only a bpm value')
            return
        if self.kind != 'window_summary' or self.bpm is not None or not has_stats:
            raise ValueError('Expected a heart rate window with statistics only')
        if low is not None and high is not None and low > high:
            raise ValueError('Heart rate minimum exceeds maximum')
        for value in (self.mean_bpm, self.median_bpm):
            if value is not None and ((low is not None and value < low) or
                                      (high is not None and value > high)):
                raise ValueError('Heart rate statistic outside reported bounds')


@dataclass(frozen=True)
class HeartRateEstimate(ValidatedPayload):
    behavior: str
    bpm: float
    lookback_days: int | None = None
    relations: tuple[EntityRelation, ...] = ()

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.bpm)
        if self.behavior not in ('resting', 'walking'):
            raise ValueError('Unknown heart rate estimate behavior')
        if self.lookback_days is not None and self.lookback_days <= 0:
            raise ValueError('Lookback days must be positive')

    def has_behavior_event(self) -> bool:
        return any(
            link.relation == 'assessment_of'
            and link.target.source and link.target.resource and link.target.upstream_id
            for link in self.relations
        )


@dataclass(frozen=True)
class MeasurementGroup(ValidatedPayload):
    kind: str
    members: tuple[SourceReference, ...] = ()
    algorithm: str | None = None


@dataclass(frozen=True)
class NamedQuantity(ValidatedPayload):
    name: str
    value: float
    unit: str

    def __post_init__(self):
        super().__post_init__()
        # Distance remaining to a goal is a signed difference.
        if (self.unit in ('s', 'm', 'kg', 'kcal', 'count', 'MET min')
                and (self.name, self.unit) != ('meters_to_target', 'm')):
            _nonnegative(self.value)


@dataclass(frozen=True)
class HealthProfile(ValidatedPayload):
    reported_age: int | None = None
    biological_sex: str | None = None
    height_m: float | None = None
    weight_kg: float | None = None
    birth_date: str | None = None
    effective_date: str | None = None

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.reported_age, self.height_m, self.weight_kg)
        from datetime import date
        for value in (self.birth_date, self.effective_date):
            if value is not None:
                date.fromisoformat(value)


@dataclass(frozen=True)
class CategoryEvent(ValidatedPayload):
    domain: str
    value: str
    source_value: str
    method: str = 'source_unknown'


@dataclass(frozen=True)
class CategoryInterval(CategoryEvent):
    pass


@dataclass(frozen=True)
class SleepStageInterval(ValidatedPayload):
    stage: str
    source_stage: str
    method: str
    offset_seconds: float
    duration_seconds: float

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.offset_seconds, self.duration_seconds)
        if self.stage not in ('in_bed', 'awake', 'asleep_unspecified', 'light', 'core', 'deep', 'rem', 'unknown', 'no_data'):
            raise ValueError('Unknown normalized sleep stage')


@dataclass(frozen=True)
class SleepEpisode(ValidatedPayload):
    kind: str | None = None
    time_in_bed: float | None = None
    total_sleep_duration: float | None = None
    awake_time: float | None = None
    deep_sleep_duration: float | None = None
    light_sleep_duration: float | None = None
    rem_sleep_duration: float | None = None
    latency: float | None = None
    restless_periods: int | None = None
    algorithm: str | None = None
    relations: tuple[EntityRelation, ...] = ()

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.time_in_bed, self.total_sleep_duration, self.awake_time,
                     self.deep_sleep_duration, self.light_sleep_duration,
                     self.rem_sleep_duration, self.latency, self.restless_periods)


@dataclass(frozen=True)
class SleepAssessment(ValidatedPayload):
    scores: tuple[Score, ...] = ()
    contributors: tuple[Score, ...] = ()
    efficiency: float | None = None
    relations: tuple[EntityRelation, ...] = ()
    sleep_score_delta: float | None = None
    readiness_score_delta: float | None = None

    def __post_init__(self):
        super().__post_init__()
        if self.efficiency is not None and not 0 <= self.efficiency <= 1:
            raise ValueError('Efficiency outside [0, 1]')


@dataclass(frozen=True)
class WorkoutSession(ValidatedPayload):
    activity: str
    energy_kcal: float | None = None
    distance_m: float | None = None
    intensity: str | None = None
    label: str | None = None
    recording_method: str | None = None
    scores: tuple[Score, ...] = ()
    relations: tuple[EntityRelation, ...] = ()

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.energy_kcal, self.distance_m)


@dataclass(frozen=True)
class DailyActivity(ValidatedPayload):
    steps: int | None = None
    active_energy_kcal: float | None = None
    total_energy_kcal: float | None = None
    equivalent_walking_distance_m: float | None = None
    scores: tuple[Score, ...] = ()
    contributors: tuple[Score, ...] = ()
    quantities: tuple[NamedQuantity, ...] = ()
    day_boundary: str = 'source_defined'

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.steps, self.active_energy_kcal, self.total_energy_kcal, self.equivalent_walking_distance_m)


@dataclass(frozen=True)
class PhysiologicalCycle(ValidatedPayload):
    steps: int | None = None
    energy_kcal: float | None = None
    score: Score | None = None
    relations: tuple[EntityRelation, ...] = ()

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.steps, self.energy_kcal)


@dataclass(frozen=True)
class RecoveryAssessment(ValidatedPayload):
    scores: tuple[Score, ...] = ()
    contributors: tuple[Score, ...] = ()
    relations: tuple[EntityRelation, ...] = ()
    calibration_state: str | None = None


@dataclass(frozen=True)
class WellbeingAssessment(ValidatedPayload):
    kind: str
    category: str | None = None
    scores: tuple[Score, ...] = ()
    contributors: tuple[Score, ...] = ()
    quantities: tuple[NamedQuantity, ...] = ()


@dataclass(frozen=True)
class MindfulnessSession(ValidatedPayload):
    kind: str
    mood: str | None = None
    relations: tuple[EntityRelation, ...] = ()


@dataclass(frozen=True)
class Annotation(ValidatedPayload):
    codes: tuple[str, ...] = ()
    text: str | None = None
    comment: str | None = None
    custom_name: str | None = None
    end_date: str | None = None
    local_start_time: str | None = None
    local_end_time: str | None = None


@dataclass(frozen=True)
class RestEpisode(ValidatedPayload):
    timestamp: str
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class RestPeriod(ValidatedPayload):
    start_date: str | None = None
    end_date: str | None = None
    episodes: tuple[RestEpisode, ...] = ()


@dataclass(frozen=True)
class SleepRecommendation(ValidatedPayload):
    status: str | None = None
    recommendation: str | None = None
    timezone_offset_seconds: int | None = None
    start_offset_seconds: int | None = None
    end_offset_seconds: int | None = None


@dataclass(frozen=True)
class SignalSample(ValidatedPayload):
    offset_seconds: float
    value: float | None = None
    category: str | None = None
    state: str = 'present'
    timestamp: str | None = None

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.offset_seconds)
        if self.state not in FIELD_STATES or (self.value is not None and self.category is not None):
            raise ValueError('Invalid signal sample state/value')
        if self.state == 'present' and self.value is None and self.category is None:
            raise ValueError('Present sample requires a value/category')
        if self.state != 'present' and (self.value is not None or self.category is not None):
            raise ValueError('Non-present sample cannot have a value')


@dataclass(frozen=True)
class SignalSeries(ValidatedPayload):
    metric: str
    unit: str
    method: str = 'source_unknown'
    aggregation: str = 'point'
    context: str | None = None
    interval_seconds: float | None = None
    samples: tuple[SignalSample, ...] = ()
    parent: SourceReference | None = None
    chunk_index: int = 0

    def __post_init__(self):
        super().__post_init__()
        if len(self.samples) > MAX_SIGNAL_SAMPLES or self.chunk_index < 0:
            raise ValueError('Signal chunk exceeds storage bound')
        if self.unit != 'category':
            if METRIC_UNITS.get(self.metric) != self.unit:
                raise ValueError('Invalid signal metric/unit')
            for sample in self.samples:
                if sample.value is not None:
                    Observation(self.metric, sample.value, self.unit, self.method, self.aggregation, self.context)
                if sample.category is not None:
                    raise ValueError('Numeric signal cannot contain categories')
        elif any(sample.value is not None for sample in self.samples):
            raise ValueError('Category signal cannot contain quantities')
        if self.interval_seconds is not None and self.interval_seconds <= 0:
            raise ValueError('Signal interval must be positive')
        if any(b.offset_seconds < a.offset_seconds for a, b in zip(self.samples, self.samples[1:])):
            raise ValueError('Signal offsets must be ordered')


@dataclass(frozen=True)
class DeviceSnapshot(ValidatedPayload):
    device_id: str
    manufacturer: str = 'Oura'
    hardware: str | None = None
    firmware: str | None = None
    color: str | None = None
    design: str | None = None
    size: int | None = None
    setup_at: str | None = None


@dataclass(frozen=True)
class DeviceObservation(ValidatedPayload):
    battery_level: float | None = None
    charging: bool | None = None
    in_charger: bool | None = None
    device: SourceReference | None = None

    def __post_init__(self):
        super().__post_init__()
        if self.battery_level is not None and not 0 <= self.battery_level <= 1:
            raise ValueError('Battery ratio outside [0, 1]')


ENTITY_TYPES = {
    'heart_rate': HeartRate, 'heart_rate_estimate': HeartRateEstimate,
    'observation': Observation, 'health_profile': HealthProfile,
    'category_event': CategoryEvent, 'category_interval': CategoryInterval,
    'sleep_episode': SleepEpisode, 'sleep_stage_interval': SleepStageInterval,
    'sleep_assessment': SleepAssessment, 'workout_session': WorkoutSession,
    'daily_activity': DailyActivity, 'physiological_cycle': PhysiologicalCycle,
    'recovery_assessment': RecoveryAssessment, 'wellbeing_assessment': WellbeingAssessment,
    'mindfulness_session': MindfulnessSession, 'annotation': Annotation,
    'rest_period': RestPeriod, 'sleep_recommendation': SleepRecommendation,
    'signal_series': SignalSeries, 'measurement_group': MeasurementGroup,
    'entity_relation': EntityRelation, 'device_snapshot': DeviceSnapshot,
    'device_observation': DeviceObservation,
}


def _decode(annotation, value):
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType):
        for option in get_args(annotation):
            try:
                return _decode(option, value)
            except (TypeError, ValueError):
                pass
        raise ValueError('Invalid optional payload value')
    if origin is tuple:
        if not isinstance(value, (list, tuple)):
            raise ValueError('Expected a sequence')
        return tuple(_decode(get_args(annotation)[0], item) for item in value)
    if isinstance(annotation, type) and issubclass(annotation, ValidatedPayload):
        if not isinstance(value, dict):
            raise ValueError('Expected a typed payload object')
        hints = get_type_hints(annotation)
        if set(value) - set(hints):
            raise ValueError('Unknown public payload fields')
        try:
            return annotation(**{name: _decode(hints[name], item) for name, item in value.items()})
        except TypeError as exc:
            raise ValueError('Missing required public payload fields') from exc
    if not _matches(value, annotation):
        raise ValueError('Invalid payload field type')
    return value


def decode_payload(entity_type: str, payload: dict) -> ValidatedPayload:
    """Decode persisted JSON without accepting an untyped platform escape hatch."""
    if entity_type not in ENTITY_TYPES:
        raise ValueError('Unknown health entity type')
    return _decode(ENTITY_TYPES[entity_type], payload)


def _projection_time(value: str | None) -> datetime | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Projection timestamps require an offset')
    return parsed


@dataclass(frozen=True)
class Projection:
    key: str
    entity_type: str
    payload: ValidatedPayload
    start: str | None = None
    end: str | None = None
    reporting_date: str | None = None
    field_states: dict[str, str] = field(default_factory=dict)
    lineage: dict = field(default_factory=dict)
    origin_identity: OriginIdentity | None = None

    def __post_init__(self):
        if not self.key or self.entity_type not in ENTITY_TYPES or type(self.payload) is not ENTITY_TYPES[self.entity_type]:
            raise ValueError('Invalid projection type/key')
        if self.origin_identity is not None and not isinstance(self.origin_identity, OriginIdentity):
            raise ValueError('Projection requires a typed verified origin identity')
        if any(state not in FIELD_STATES for state in self.field_states.values()):
            raise ValueError('Invalid projection field state')
        if self.reporting_date is not None:
            date.fromisoformat(self.reporting_date)
        start, end = _projection_time(self.start), _projection_time(self.end)
        if start is not None and end is not None and end < start:
            raise ValueError('Projection end precedes start')

        if isinstance(self.payload, (HeartRate, HeartRateEstimate)):
            if end is not None and (start is None or end <= start):
                raise ValueError('Heart rate intervals require positive duration')
        if isinstance(self.payload, HeartRate):
            requires_end = self.payload.kind != 'point' and not self.payload.window_open
            if start is None or requires_end != (end is not None):
                raise ValueError('Invalid time boundaries for heart rate kind')
        elif isinstance(self.payload, HeartRateEstimate):
            if start is None and self.reporting_date is None and not self.payload.has_behavior_event():
                raise ValueError('Heart rate estimate requires a time, reporting date or behavior event')
