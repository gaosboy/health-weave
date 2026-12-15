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
                          'not_applicable', 'conflict', 'unknown', 'unreadable'))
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
    'hrv': 'ms',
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
    relations: tuple[EntityRelation, ...] = ()
    sample_group: str | None = None

    def __post_init__(self):
        super().__post_init__()
        low, high = self.minimum_bpm, self.maximum_bpm
        stats = (low, high, self.mean_bpm, self.median_bpm, self.representative_bpm)
        _nonnegative(self.bpm, *stats)
        has_stats = any(value is not None for value in stats)
        if self.sample_group is not None and not self.sample_group.strip():
            raise ValueError('Invalid sample group')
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
    body_mass_index: float | None = None
    body_fat_ratio: float | None = None
    lean_body_mass_kg: float | None = None
    waist_circumference_m: float | None = None
    blood_type: str | None = None

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.reported_age)
        for value in (self.height_m, self.weight_kg, self.body_mass_index,
                      self.lean_body_mass_kg, self.waist_circumference_m):
            if value is not None:
                _positive(value)
        if self.body_fat_ratio is not None and not 0 <= self.body_fat_ratio <= 1:
            raise ValueError('Invalid body fat ratio')
        if self.biological_sex not in (None, 'male', 'female', 'other'):
            raise ValueError('Invalid biological sex')
        if self.blood_type not in (None, 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'):
            raise ValueError('Invalid blood type')
        from datetime import date
        for value in (self.birth_date, self.effective_date):
            if value is not None:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError('Expected a calendar date')


MODEL_VERSION = '3'
PROFILE_UNITS = {
    'height_m': 'm', 'weight_kg': 'kg', 'body_mass_index': 'count',
    'body_fat_ratio': 'ratio', 'lean_body_mass_kg': 'kg', 'waist_circumference_m': 'm',
    'reported_age': 'years', 'birth_date': None, 'biological_sex': None, 'blood_type': None,
}


@dataclass(frozen=True)
class ProfileField(ValidatedPayload):
    name: str
    value: str | float | None
    observed_at: str
    unit: str | None = None
    state: str = 'present'
    source_value: str | None = None

    def __post_init__(self):
        super().__post_init__()
        _projection_time(self.observed_at)
        if self.name not in PROFILE_UNITS or self.unit != PROFILE_UNITS[self.name]:
            raise ValueError('Invalid profile field or unit')
        if self.state not in ('present', 'explicit_null', 'unknown', 'not_authorized', 'unreadable'):
            raise ValueError('Invalid profile evidence state')
        if (self.value is not None) != (self.state == 'present'):
            raise ValueError('Inconsistent profile evidence')
        if self.unit and self.state != 'present':
            raise ValueError('Measurements require a reported value')
        HealthProfile(**{self.name: self.value})


def _positive(value):
    if value <= 0:
        raise ValueError('Expected a positive quantity')


@dataclass(frozen=True)
class BodyHeight(ValidatedPayload):
    height_m: float

    def __post_init__(self):
        super().__post_init__()
        _positive(self.height_m)


@dataclass(frozen=True)
class BodyWeight(ValidatedPayload):
    weight_kg: float

    def __post_init__(self):
        super().__post_init__()
        _positive(self.weight_kg)


@dataclass(frozen=True)
class HeartRateVariability(ValidatedPayload):
    value_ms: float
    method: str

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.value_ms)
        if self.method not in ('sdnn', 'rmssd'):
            raise ValueError('Unknown variability method')


class Vital(ValidatedPayload):
    def __post_init__(self):
        super().__post_init__()
        if self.aggregation not in ('point', 'mean', 'minimum', 'maximum'):
            raise ValueError('Invalid vital aggregation')


@dataclass(frozen=True)
class OxygenSaturation(Vital):
    ratio: float
    aggregation: str = 'point'

    def __post_init__(self):
        super().__post_init__()
        if not 0 <= self.ratio <= 1:
            raise ValueError('Invalid oxygen saturation')


@dataclass(frozen=True)
class RespiratoryRate(Vital):
    breaths_per_minute: float
    aggregation: str = 'point'

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.breaths_per_minute)


@dataclass(frozen=True)
class BodyTemperature(Vital):
    celsius: float
    site: str | None = None
    aggregation: str = 'point'

    def __post_init__(self):
        super().__post_init__()
        if self.celsius < -273.15:
            raise ValueError('Temperature below absolute zero')


@dataclass(frozen=True)
class PressureMember(ValidatedPayload):
    correlation_id: str
    member_id: str
    conversion: str
    resource: str | None = None

    def __post_init__(self):
        super().__post_init__()
        if self.resource is not None and not self.resource.strip():
            raise ValueError('Invalid member resource')
        if not all(x.strip() for x in (self.correlation_id, self.member_id, self.conversion)):
            raise ValueError('Missing pressure member evidence')


@dataclass(frozen=True)
class BloodPressure(ValidatedPayload):
    systolic_mmhg: float
    diastolic_mmhg: float
    systolic: PressureMember
    diastolic: PressureMember

    def __post_init__(self):
        super().__post_init__()
        _positive(self.systolic_mmhg)
        _positive(self.diastolic_mmhg)
        if (self.systolic.correlation_id != self.diastolic.correlation_id
                or self.systolic.member_id == self.diastolic.member_id):
            raise ValueError('Expected distinct members of one correlation')


@dataclass(frozen=True)
class StepCount(ValidatedPayload):
    count: float

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.count)


@dataclass(frozen=True)
class EnergyExpenditure(ValidatedPayload):
    kind: str
    kcal: float

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.kcal)
        if self.kind not in ('active', 'basal'):
            raise ValueError('Invalid expenditure kind')


@dataclass(frozen=True)
class ActivityDistance(ValidatedPayload):
    meters: float
    kind: str = 'walking_or_running'

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.meters)
        if self.kind != 'walking_or_running':
            raise ValueError('Invalid activity distance kind')


@dataclass(frozen=True)
class ActivityRingSummary(ValidatedPayload):
    move_mode: str
    timezone: str
    move_energy_kcal: float | None = None
    move_energy_goal_kcal: float | None = None
    move_duration_seconds: float | None = None
    move_duration_goal_seconds: float | None = None
    exercise_duration_seconds: float | None = None
    exercise_duration_goal_seconds: float | None = None
    stand_hours: int | None = None
    stand_goal_hours: int | None = None

    def __post_init__(self):
        super().__post_init__()
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError('Unknown ring timezone') from None
        if self.move_mode not in ('energy', 'duration'):
            raise ValueError('Invalid move mode')
        for item in fields(self)[2:]:
            value = getattr(self, item.name)
            _nonnegative(value)
            if value is not None and item.name.startswith('move_') and not item.name.startswith('move_' + self.move_mode):
                raise ValueError('Move value does not match mode')


@dataclass(frozen=True)
class StageDurations(ValidatedPayload):
    core: float | None = None
    deep: float | None = None
    rem: float | None = None
    asleep_unspecified: float | None = None
    light: float | None = None

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(*vars(self).values())


@dataclass(frozen=True)
class Sleep(ValidatedPayload):
    window_basis: str
    kind: str = 'unknown'
    in_bed_seconds: float | None = None
    total_sleep_seconds: float | None = None
    observed_asleep_seconds: float | None = None
    observed_awake_seconds: float | None = None
    stage_durations: StageDurations = StageDurations()
    stage_ids: tuple[str, ...] = ()
    assessment_ids: tuple[str, ...] = ()
    gap_seconds: float | None = None
    conflict_seconds: float | None = None
    coverage: str = 'unknown'

    def __post_init__(self):
        super().__post_init__()
        if self.kind not in ('main', 'nap', 'unknown') or self.window_basis not in ('in_bed', 'reported'):
            raise ValueError('Invalid sleep window semantics')
        if self.coverage not in ('unknown', 'complete', 'partial', 'conflict'):
            raise ValueError('Invalid sleep coverage')
        _nonnegative(self.in_bed_seconds, self.total_sleep_seconds, self.observed_asleep_seconds,
                     self.observed_awake_seconds, self.gap_seconds, self.conflict_seconds)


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
    offset_seconds: float | None
    duration_seconds: float

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.offset_seconds)
        _positive(self.duration_seconds)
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
    active_duration_seconds: float | None = None

    def __post_init__(self):
        super().__post_init__()
        _nonnegative(self.energy_kcal, self.distance_m, self.active_duration_seconds)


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
    'body_height': BodyHeight, 'body_weight': BodyWeight, 'heart_rate_variability': HeartRateVariability,
    'oxygen_saturation': OxygenSaturation, 'respiratory_rate': RespiratoryRate,
    'body_temperature': BodyTemperature, 'blood_pressure': BloodPressure, 'step_count': StepCount,
    'energy_expenditure': EnergyExpenditure, 'activity_distance': ActivityDistance,
    'activity_ring_summary': ActivityRingSummary, 'sleep': Sleep,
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
    if not isinstance(value, str):
        raise ValueError('Expected an ISO timestamp')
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
    native_source: str | None = None
    sleep_id: str | None = None

    def __post_init__(self):
        if not self.key or self.entity_type not in ENTITY_TYPES or type(self.payload) is not ENTITY_TYPES[self.entity_type]:
            raise ValueError('Invalid projection type/key')
        if self.origin_identity is not None and not isinstance(self.origin_identity, OriginIdentity):
            raise ValueError('Projection requires a typed verified origin identity')
        if any(state not in FIELD_STATES for state in self.field_states.values()):
            raise ValueError('Invalid projection field state')
        if self.reporting_date is not None:
            if not isinstance(self.reporting_date, str) or date.fromisoformat(self.reporting_date).isoformat() != self.reporting_date:
                raise ValueError('Expected a reporting date')
        start, end = _projection_time(self.start), _projection_time(self.end)
        if start is not None and end is not None and end < start:
            raise ValueError('Projection end precedes start')

        payload = self.payload
        for key in (self.native_source, self.sleep_id):
            if key is not None and (not isinstance(key, str) or not key.strip()):
                raise ValueError('Invalid source or sleep reference')
        if self.sleep_id and not isinstance(payload, (SleepStageInterval, SleepAssessment)):
            raise ValueError('Unexpected sleep reference')
        if isinstance(payload, (BodyHeight, BodyWeight, HeartRateVariability, BloodPressure, Vital)) and not start:
            raise ValueError('Measurement requires a timestamp')
        if isinstance(payload, (BodyHeight, BodyWeight, HeartRateVariability, BloodPressure, Vital,
                                StepCount, EnergyExpenditure, ActivityDistance, ActivityRingSummary)):
            for item in fields(payload):
                state = self.field_states.get(item.name)
                if state and (state == 'present') != (getattr(payload, item.name) is not None):
                    raise ValueError('Inconsistent measurement field state')
        if isinstance(payload, Vital) and ((payload.aggregation == 'point') != (end is None)):
            raise ValueError('Vital time shape does not match aggregation')
        relative_stage = (isinstance(payload, SleepStageInterval) and payload.offset_seconds is not None
                          and not (self.native_source or self.sleep_id or start or end))
        interval = isinstance(payload, (Sleep, StepCount, EnergyExpenditure, ActivityDistance, ActivityRingSummary))
        if isinstance(payload, SleepStageInterval):
            interval = not relative_stage
        if isinstance(payload, (WorkoutSession, MindfulnessSession)):
            interval = end is not None or getattr(payload, 'active_duration_seconds', None) is not None
        if interval or (isinstance(payload, Vital) and end):
            if not start or not end or end <= start:
                raise ValueError('Expected a positive interval')
            seconds = (end - start).total_seconds()
            if isinstance(payload, SleepStageInterval) and payload.duration_seconds != seconds:
                raise ValueError('Stage duration differs from interval')
            if isinstance(payload, WorkoutSession) and (payload.active_duration_seconds or 0) > seconds:
                raise ValueError('Active duration exceeds workout window')
            if isinstance(payload, Sleep):
                if payload.stage_ids or payload.assessment_ids or payload != Sleep(
                        payload.window_basis, payload.kind, payload.in_bed_seconds, payload.total_sleep_seconds):
                    raise ValueError('Sleep derivatives are assigned by Engine')
                if max(payload.total_sleep_seconds or 0, payload.in_bed_seconds or 0) > seconds:
                    raise ValueError('Sleep duration exceeds window')
                if payload.window_basis == 'in_bed' and payload.in_bed_seconds not in (None, seconds):
                    raise ValueError('In-bed duration differs from window')
            if isinstance(payload, ActivityRingSummary) and not self.reporting_date:
                raise ValueError('Ring summary requires a reporting date')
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
