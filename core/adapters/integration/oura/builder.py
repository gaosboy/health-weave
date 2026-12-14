"""Shared output construction and bounded field inventory for Oura rules."""
from datetime import datetime, timedelta
from ....language.models import HealthError

from ....language.health.entities import (
    EntityRelation, Observation, Projection, SignalSample, SignalSeries,
    SourceReference, Score, MAX_SIGNAL_SAMPLES,
)

CHANNEL_SCHEMA_VERSION = 'oura-openapi-1.43'
# Tuple outputs remain bounded even for an adversarial record inside a bounded
# HTTP page. Oversized records stay archived/channel-persisted and pending.
MAX_PROJECTIONS = 4096
MAX_DECODED_SAMPLES = 32768
MAX_MAPPING_WORK = 65536
MAX_FIELD_NAME_CHARACTERS = 16384
MAX_SOURCE_DEPTH = 32

# Snapshot-reviewed inventory. Paths include each nested leaf and array item;
# classifications describe supported encodings, with actual coverage below.
_ACTIVITY_CONTRIBUTORS = 'meet_daily_targets move_every_hour recovery_time stay_active training_frequency training_volume'.split()
_READINESS_CONTRIBUTORS = 'activity_balance body_temperature hrv_balance previous_day_activity previous_night recovery_index resting_heart_rate sleep_balance sleep_regularity'.split()
_SLEEP_CONTRIBUTORS = 'deep_sleep efficiency latency rem_sleep restfulness timing total_sleep'.split()
_SAMPLE_FIELDS = ('interval', 'items[]', 'timestamp')
_RESOURCE_FIELDS = {
    'daily_activity': ('PublicDailyActivity', '''id active_calories average_met_minutes class_5_min day equivalent_walking_distance high_activity_met_minutes high_activity_time inactivity_alerts low_activity_met_minutes low_activity_time medium_activity_met_minutes medium_activity_time meters_to_target non_wear_time resting_time score sedentary_met_minutes sedentary_time steps target_calories target_meters timestamp total_calories'''.split()
                       + ['contributors.' + k for k in _ACTIVITY_CONTRIBUTORS] + ['met.' + k for k in _SAMPLE_FIELDS]),
    'daily_sleep': ('PublicDailySleep', ['id', 'day', 'score', 'timestamp'] + ['contributors.' + k for k in _SLEEP_CONTRIBUTORS]),
    'daily_readiness': ('PublicDailyReadiness', ['id', 'day', 'score', 'timestamp', 'temperature_deviation', 'temperature_trend_deviation'] + ['contributors.' + k for k in _READINESS_CONTRIBUTORS]),
    'sleep': ('PublicModifiedSleepModel', '''id average_breath average_heart_rate average_hrv awake_time bedtime_end bedtime_start day deep_sleep_duration efficiency latency light_sleep_duration low_battery_alert lowest_heart_rate movement_30_sec period readiness_score_delta rem_sleep_duration restless_periods sleep_algorithm_version sleep_analysis_reason sleep_phase_30_sec sleep_phase_5_min sleep_score_delta time_in_bed total_sleep_duration type ring_id app_sleep_phase_5_min'''.split()
              + [f'{f}.{k}' for f in ('heart_rate', 'hrv') for k in _SAMPLE_FIELDS]
              + ['readiness.' + k for k in ('score', 'temperature_deviation', 'temperature_trend_deviation')]
              + ['readiness.contributors.' + k for k in _READINESS_CONTRIBUTORS]),
    'heartrate': ('PublicHeartRateRow', ['timestamp', 'timestamp_unix', 'bpm', 'source']),
    'daily_spo2': ('PublicDailySpO2', ['id', 'day', 'breathing_disturbance_index', 'spo2_percentage.average']),
    'daily_cardiovascular_age': ('PublicDailyCardiovascularAge', ['id', 'day', 'pulse_wave_velocity', 'vascular_age']),
    'vO2_max': ('PublicVO2Max', ['id', 'day', 'timestamp', 'vo2_max']),
    'workout': ('PublicWorkout', ['id', 'activity', 'calories', 'day', 'distance', 'end_datetime', 'intensity', 'label', 'source', 'start_datetime']),
    'daily_stress': ('PublicDailyStress', ['id', 'day', 'day_summary', 'recovery_high', 'stress_high']),
    'daily_resilience': ('DailyResilienceModel', ['id', 'day', 'level', 'contributors.sleep_recovery', 'contributors.daytime_recovery', 'contributors.stress']),
    'session': ('PublicSession', ['id', 'day', 'end_datetime', 'mood', 'start_datetime', 'type'] + [f'{f}.{k}' for f in ('heart_rate', 'heart_rate_variability', 'motion_count') for k in _SAMPLE_FIELDS]),
    'tag': ('TagModel', ['id', 'day', 'text', 'timestamp', 'tags[]']),
    'enhanced_tag': ('EnhancedTagModel', ['id', 'tag_type_code', 'start_time', 'end_time', 'start_day', 'end_day', 'comment', 'custom_name']),
    'rest_mode_period': ('PublicRestModePeriod', ['id', 'end_day', 'end_time', 'episodes[].tags[]', 'episodes[].timestamp', 'start_day', 'start_time']),
    'sleep_time': ('PublicSleepTime', ['id', 'day', 'optimal_bedtime.day_tz', 'optimal_bedtime.end_offset', 'optimal_bedtime.start_offset', 'recommendation', 'status']),
    'personal_info': ('PersonalInfoResponse', ['id', 'age', 'weight', 'height', 'biological_sex', 'email']),
    'ring_configuration': ('PublicRingConfiguration', ['id', 'color', 'design', 'firmware_version', 'hardware_type', 'set_up_at', 'size']),
    'ring_battery_level': ('PublicRingBatteryLevelRow', ['timestamp', 'timestamp_unix', 'charging', 'in_charger', 'level']),
}
_CHANNEL_ONLY = {
    ('sleep', 'period'): 'ECore internal period identifier; source identity remains on revision lineage.',
    ('sleep', 'sleep_analysis_reason'): 'Source processing/update reason, not a physiological quantity.',
    ('sleep', 'low_battery_alert'): 'Sleep-specific device alert without a dated battery measurement.',
    ('sleep', 'ring_id'): 'Deprecated nullable opaque ring identifier; no reliable device relationship.',
    ('sleep', 'app_sleep_phase_5_min'): 'Transitional app-aligned duplicate encoding; primary stage streams retain their own methods.',
    ('personal_info', 'email'): 'Private account contact information, not unified health data.',
}



def _destination(resource, path):
    root = path.split('.')[0].replace('[]', '')
    if path in ('day', 'start_day', 'end_day'):
        return 'Source reporting date and optional typed period/end-date fields; never fabricated UTC instants.'
    if path in ('timestamp', 'bedtime_start', 'bedtime_end', 'start_datetime', 'end_datetime', 'start_time', 'end_time'):
        return 'Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates.'
    if resource == 'heartrate':
        return 'HeartRate point at timestamp with source context in lineage.'
    if root == 'heart_rate':
        return 'HeartRate points at timestamp plus original index times interval, linked to the parent event.'
    if root in ('average_heart_rate', 'lowest_heart_rate'):
        return 'HeartRate sleep window summary. The long_sleep minimum also supplies a resting HeartRateEstimate.'
    if root in ('hrv', 'heart_rate_variability', 'motion_count', 'met', 'class_5_min', 'movement_30_sec'):
        return 'SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference.'
    if root in ('sleep_phase_30_sec', 'sleep_phase_5_min'):
        return 'SleepStageInterval with source method, source code, duration and actual interval; unknown codes remain channel-only.'
    if resource == 'daily_activity':
        if root == 'contributors':
            return 'DailyActivity.contributors native Oura activity contributor Score; never physiological measurements.'
        return 'DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning.'
    if resource in ('daily_sleep', 'daily_readiness') or root == 'readiness':
        if 'temperature' in path and root != 'contributors' and '.contributors.' not in path:
            return 'Signed Celsius temperature-deviation Observation; distinct from absolute temperature.'
        return 'SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct.'
    if resource == 'sleep':
        if root in ('average_breath', 'average_hrv'):
            return 'Sleep-related Observation with mean/minimum aggregation; HRV method explicitly oura_unknown.'
        if root in ('efficiency', 'sleep_score_delta', 'readiness_score_delta'):
            return 'SleepAssessment efficiency ratio or signed native score delta linked to SleepEpisode.'
        return 'SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration.'
    if resource in ('daily_spo2', 'daily_cardiovascular_age', 'vO2_max'):
        return 'Observation with canonical metric/unit, aggregation and context; SpO2 percent divides by 100 with formula lineage.'
    if resource == 'workout':
        return 'WorkoutSession named field; kcal/distance also project linked interval-sum Observations.'
    if resource == 'daily_resilience':
        return 'WellbeingAssessment category or NamedQuantity with oura_resilience_native unit; no undocumented numeric score scale.'
    if resource == 'daily_stress':
        return 'WellbeingAssessment category or stress/recovery duration NamedQuantity in seconds.'
    if resource == 'session':
        return 'MindfulnessSession kind or source mood; related signals remain independent bounded entities.'
    if resource in ('tag', 'enhanced_tag'):
        return 'Annotation source labels/codes/text/comment/custom name or local source times preserved verbatim.'
    if resource == 'rest_mode_period':
        return 'RestPeriod source date bounds and typed RestEpisode timestamps/tag labels.'
    if resource == 'sleep_time':
        return 'SleepRecommendation status/action and date-relative optimal window with original signed second offsets.'
    if resource == 'personal_info':
        return 'HealthProfile reported age, biological sex, height in meters or weight in kilograms; never infer birth date.'
    if resource == 'ring_configuration':
        return 'DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology.'
    if resource == 'ring_battery_level':
        return 'DeviceObservation battery ratio (percent / 100), charging or charger state.'
    raise ValueError('Unclassified resource')


def _inventory():
    result = {}
    for resource, (schema, paths) in _RESOURCE_FIELDS.items():
        entries = {}
        for path in paths:
            if (resource, path) in _CHANNEL_ONLY:
                classification, reason = 'channel_only', _CHANNEL_ONLY[resource, path]
            elif path in ('id', 'timestamp_unix'):
                classification, reason = 'metadata', 'Immutable source identity or redundant source time retained in channel evidence and lineage.'
            else:
                classification, reason = 'mapped', _destination(resource, path)
            entries[path] = {'classification': classification, 'reason': reason}
        result[resource] = {'schema': schema, 'fields': entries}
    return result


MAPPING_INVENTORY = _inventory()


def mapping_coverage(resource, payload):
    """Report names only; never expose unknown raw source values."""
    inventory = MAPPING_INVENTORY[resource]['fields']
    known = {path.split('.')[0].replace('[]', '') for path in inventory}
    channel_only = {path for path, info in inventory.items() if info['classification'] == 'channel_only'}
    unknown = set(payload) - known
    # Additive nested properties are retained in the channel model as well.
    def walk(value, prefix=''):
        if isinstance(value, dict):
            for key, item in value.items():
                path = f'{prefix}.{key}' if prefix else key
                if path not in inventory and not any(k.startswith(path + '.') or k.startswith(path + '[]') for k in inventory):
                    unknown.add(path)
                else:
                    walk(item, path)
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            for item in value:
                walk(item, prefix + '[]')
    walk(payload)
    for key, codes in (('sleep_phase_30_sec', '1234'), ('sleep_phase_5_min', '1234'),
                       ('movement_30_sec', '1234'), ('class_5_min', '012345')):
        value = payload.get(key)
        if value is not None and (not isinstance(value, str) or any(c not in codes for c in value)):
            channel_only.add(key)
    for key in ('heart_rate', 'hrv', 'heart_rate_variability', 'motion_count', 'met'):
        value = payload.get(key)
        if value is not None and (not isinstance(value, dict) or not isinstance(value.get('items'), list)):
            channel_only.add(key)
    return {'channel_only': sorted(channel_only), 'unknown': sorted(unknown)}


def _state(payload, path):
    value = payload
    for part in path.split('.'):
        if value is None:
            return 'explicit_null'
        if not isinstance(value, dict) or part not in value:
            return 'not_reported'
        value = value[part]
    return 'explicit_null' if value is None else 'present'


def _instant(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('Invalid Oura timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    # LocalDateTime (enhanced tags) does not promise an offset. Never invent one.
    return value if parsed.tzinfo is not None else None


def _shift(value, seconds):
    return (datetime.fromisoformat(value.replace('Z', '+00:00')) + timedelta(seconds=seconds)).isoformat() if value else None


def _score(data, name, system='oura', path='score'):
    state = _state(data, path)
    return Score(system, name, data.get(path), state=state)


def _contributors(data, names, system):
    values = data.get('contributors') or {}
    return tuple(Score(system, key, values[key], state='explicit_null' if values[key] is None else 'present') for key in names if key in values)


def _budget_failure():
    raise HealthError('MAPPING_BUDGET', 'Oura record exceeds the supported mapping work budget')


def _preflight_budget(resource, data):
    # Iterator frames bound traversal memory by depth, never number of siblings.
    # Count container entries before visiting them, so huge arrays fail before
    # constructing samples, intervals or a second copy of their contents.
    frames, work, name_characters = [iter((data,))], 0, 0
    while frames:
        try:
            value = next(frames[-1])
        except StopIteration:
            frames.pop()
            continue
        if isinstance(value, (dict, list)):
            work += len(value)
            if work > MAX_MAPPING_WORK or len(frames) > MAX_SOURCE_DEPTH:
                _budget_failure()
            if isinstance(value, dict):
                name_characters += sum(len(key) for key in value)
                if name_characters > MAX_FIELD_NAME_CHARACTERS:
                    _budget_failure()
                frames.append(iter(value.values()))
            else:
                frames.append(iter(value))
    fixed_projections = 1
    if resource == 'sleep':
        fixed_projections += int(any(key in data for key in ('efficiency','sleep_score_delta','readiness_score_delta')))
        fixed_projections += sum(data.get(key) is not None for key in ('average_breath', 'average_hrv'))
        minimum = data.get('lowest_heart_rate')
        fixed_projections += int(minimum is not None or data.get('average_heart_rate') is not None)
        fixed_projections += int(minimum is not None and data.get('type') == 'long_sleep')
        readiness = data.get('readiness')
        if isinstance(readiness, dict):
            fixed_projections += 1 + sum(readiness.get(key) is not None for key in ('temperature_deviation','temperature_trend_deviation'))
    elif resource == 'daily_readiness':
        fixed_projections += sum(data.get(key) is not None for key in ('temperature_deviation','temperature_trend_deviation'))
    elif resource == 'workout':
        fixed_projections += sum(data.get(key) is not None for key in ('calories','distance'))
    elif resource == 'daily_spo2':
        aggregate = data.get('spo2_percentage')
        fixed_projections += int(isinstance(aggregate,dict) and aggregate.get('average') is not None)
        fixed_projections += int(data.get('breathing_disturbance_index') is not None)
    elif resource == 'daily_cardiovascular_age':
        fixed_projections = sum(data.get(key) is not None for key in ('vascular_age','pulse_wave_velocity'))
    samples, variable_projections = 0, fixed_projections
    for key in ('heart_rate', 'hrv', 'heart_rate_variability', 'motion_count', 'met'):
        value = data.get(key)
        if isinstance(value, dict) and isinstance(value.get('items'), list):
            count = len(value['items'])
            samples += count
            if key == 'heart_rate':
                variable_projections += sum(item is not None for item in value['items'])
            else:
                variable_projections += (count + MAX_SIGNAL_SAMPLES - 1) // MAX_SIGNAL_SAMPLES
    for key in ('sleep_phase_30_sec', 'sleep_phase_5_min', 'movement_30_sec', 'class_5_min'):
        value = data.get(key)
        if not isinstance(value, str):
            continue
        samples += len(value)
        if samples > MAX_DECODED_SAMPLES:
            _budget_failure()
        if key.startswith('sleep_phase'):
            previous = None
            for code in value:
                if code != previous:
                    variable_projections += 1
                    previous = code
                    if variable_projections > MAX_PROJECTIONS:
                        _budget_failure()
        else:
            variable_projections += (len(value) + MAX_SIGNAL_SAMPLES - 1) // MAX_SIGNAL_SAMPLES
    if samples > MAX_DECODED_SAMPLES or variable_projections > MAX_PROJECTIONS:
        _budget_failure()


_DEFAULT = object()


class RecordBuilder:
    def __init__(self, revision):
        resource, data = revision.resource, revision.payload
        _preflight_budget(resource, data)
        coverage = mapping_coverage(resource, data)
        source = {
            'source': 'oura', 'account_id': revision.account_id,
            'connection_id': revision.connection_id, 'resource': resource,
            'upstream_id': revision.upstream_id, 'revision_id': revision.revision_id,
            'revision': revision.revision, 'acquisition_sequence': revision.acquisition_sequence,
            'archive_id': revision.archive_id, 'payload_hash': revision.payload_hash,
            'channel_schema_version': CHANNEL_SCHEMA_VERSION,
            'model_version': '2',
            'source_timestamp': data.get('timestamp'),
            'source_offsets': {key: value for key, value in data.items() if key in ('bedtime_start', 'bedtime_end', 'start_datetime', 'end_datetime', 'start_time', 'end_time')},
        }
        day = data.get('day', data.get('start_day'))
        start = end = None
        for key in ('bedtime_start', 'start_datetime', 'start_time'):
            if data.get(key):
                start = _instant(data[key])
                break
        for key in ('bedtime_end', 'end_datetime', 'end_time'):
            if data.get(key):
                end = _instant(data[key])
                break
        result = []
        known_fields = {p.split('.')[0].replace('[]', '') for p in MAPPING_INVENTORY[resource]['fields']}


        parent = SourceReference('oura', resource, revision.upstream_id, resource + ':primary')
        self.relation = EntityRelation('assessment_of', parent)
        self.start, self.end, self.day = start, end, day
        self.resource, self.data, self.revision = resource, data, revision
        self.source, self.coverage, self.known_fields = source, coverage, known_fields
        self.result, self.parent = result, parent

    def add(self, child, kind, payload, *, begin=_DEFAULT, finish=_DEFAULT, paths=None, value_path=None,
            original_unit=None, formula=None, evidence=None):
        resource = self.resource
        data = self.data
        day = self.day
        source = self.source
        coverage = self.coverage
        known_fields = self.known_fields
        result = self.result
        begin = self.start if begin is _DEFAULT else begin
        finish = self.end if finish is _DEFAULT else finish
        if len(result) >= MAX_PROJECTIONS:
            _budget_failure()
        selected = paths or sorted(known_fields | {path for path in MAPPING_INVENTORY[resource]['fields'] if '[]' not in path})
        states = {path: _state(data, path) for path in selected}
        lineage = {'source': dict(source), 'coverage': coverage}
        for path in selected:
            lineage[path] = {'path': '/' + path.replace('.', '/'), **source}
        aliases = {
            'daily_activity': {'active_energy_kcal': ('active_calories', 'kcal'), 'total_energy_kcal': ('total_calories', 'kcal'), 'equivalent_walking_distance_m': ('equivalent_walking_distance', 'm')},
            'workout_session': {'energy_kcal': ('calories', 'kcal'), 'distance_m': ('distance', 'm'), 'recording_method': ('source', None)},
            'health_profile': {'reported_age': ('age', 'years'), 'height_m': ('height', 'm'), 'weight_kg': ('weight', 'kg')},
            'device_snapshot': {'device_id': ('id', None), 'firmware': ('firmware_version', None), 'hardware': ('hardware_type', None), 'setup_at': ('set_up_at', None)},
            'device_observation': {'battery_level': ('level', 'percent')},
            'sleep_episode': {'kind': ('type', None), 'algorithm': ('sleep_algorithm_version', None)},
            'annotation': {'local_start_time': ('start_time', None), 'local_end_time': ('end_time', None)},
        }
        if kind == 'heart_rate' and payload.kind == 'window_summary':
            aliases[kind] = {'mean_bpm': ('average_heart_rate', 'bpm'),
                             'minimum_bpm': ('lowest_heart_rate', 'bpm')}
        for public_field, (path, unit) in aliases.get(kind, {}).items():
            states[public_field] = _state(data, path)
            lineage[public_field] = {'path': '/' + path, **source}
            if unit:
                lineage[public_field]['original_unit'] = unit
        if value_path:
            lineage['value'] = {'path': '/' + value_path.replace('.', '/'), **source}
            if original_unit:
                lineage['value']['original_unit'] = original_unit
            if formula:
                lineage['value']['formula'] = formula
        if evidence:
            lineage.update(evidence)
        result.append(Projection(f'{resource}:{child}', kind, payload, begin, finish, day, states, lineage))

    def observation(self, path, metric, unit, method='oura_unknown', aggregation='mean', context=None, factor=1, original_unit=None, formula=None):
        data = self.data
        start = self.start
        end = self.end
        resource = self.resource
        relation = self.relation
        value = data
        for part in path.split('.'):
            if not isinstance(value, dict) or part not in value:
                return
            value = value[part]
        if value is None:
            return
        # No bool coercion: a structurally invalid quantity fails mapping safely.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError('Invalid Oura numeric quantity')
        point = _instant(data.get('timestamp')) if aggregation == 'point' else start
        self.add(path, 'observation', Observation(metric, value * factor, unit, method, aggregation, context, (relation,) if resource in ('sleep', 'workout', 'session') else ()),
            begin=point, finish=end if aggregation != 'point' else None,
            paths=[path], value_path=path, original_unit=original_unit or unit, formula=formula)

    def series(self, path, metric, unit, method='oura_unknown', context=None):
        data = self.data
        parent = self.parent
        raw = data.get(path)
        if not isinstance(raw, dict) or not isinstance(raw.get('items'), list):
            return
        interval = raw.get('interval')
        if isinstance(interval, bool) or not isinstance(interval, (int, float)) or interval <= 0:
            raise ValueError('Invalid Oura sample interval')
        begin = _instant(raw.get('timestamp'))
        items = raw['items']
        for offset in range(0, len(items), MAX_SIGNAL_SAMPLES):
            samples = tuple(SignalSample(i * interval, value, state='explicit_null' if value is None else 'present')
                            for i, value in enumerate(items[offset:offset + MAX_SIGNAL_SAMPLES], offset))
            self.add(f'{path}:chunk:{offset // MAX_SIGNAL_SAMPLES}', 'signal_series',
                SignalSeries(metric, unit, method, context=context, interval_seconds=interval,
                             samples=samples, parent=parent, chunk_index=offset // MAX_SIGNAL_SAMPLES),
                begin=begin, finish=_shift(begin, len(items) * interval), paths=[path + '.interval', path + '.items', path + '.timestamp'])

    def categories(self, path, metric, mapping, interval, begin):
        data = self.data
        parent = self.parent
        raw = data.get(path)
        if not isinstance(raw, str) or any(c not in mapping for c in raw):
            return
        for offset in range(0, len(raw), MAX_SIGNAL_SAMPLES):
            samples = tuple(SignalSample(i * interval, category=mapping[c]) for i, c in enumerate(raw[offset:offset + MAX_SIGNAL_SAMPLES], offset))
            self.add(f'{path}:chunk:{offset // MAX_SIGNAL_SAMPLES}', 'signal_series',
                SignalSeries(metric, 'category', 'oura_' + path, interval_seconds=interval,
                             samples=samples, parent=parent, chunk_index=offset // MAX_SIGNAL_SAMPLES),
                begin=begin, finish=_shift(begin, len(raw) * interval), paths=[path])
