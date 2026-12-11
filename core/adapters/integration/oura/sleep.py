"""Oura integration rules for sleep."""
from itertools import groupby
from ....language.health.entities import RecoveryAssessment, SleepAssessment, SleepEpisode, SleepRecommendation, SleepStageInterval
from .builder import _READINESS_CONTRIBUTORS, _SLEEP_CONTRIBUTORS, _contributors, _score, _shift


def daily_sleep(record):
    data = record.data
    add = record.add
    add('primary', 'sleep_assessment', SleepAssessment(scores=(_score(data, 'sleep'),), contributors=_contributors(data, _SLEEP_CONTRIBUTORS, 'oura_sleep')))


def sleep(record):
    data = record.data
    start = record.start
    add = record.add
    observation = record.observation
    series = record.series
    categories = record.categories
    relation = record.relation
    add('primary', 'sleep_episode', SleepEpisode(kind=data.get('type'), time_in_bed=data.get('time_in_bed'),
        total_sleep_duration=data.get('total_sleep_duration'), awake_time=data.get('awake_time'),
        deep_sleep_duration=data.get('deep_sleep_duration'), light_sleep_duration=data.get('light_sleep_duration'),
        rem_sleep_duration=data.get('rem_sleep_duration'), latency=data.get('latency'), restless_periods=data.get('restless_periods'),
        algorithm=data.get('sleep_algorithm_version')))
    if any(key in data for key in ('efficiency', 'sleep_score_delta', 'readiness_score_delta')):
        add('assessment', 'sleep_assessment', SleepAssessment(efficiency=None if data.get('efficiency') is None else data['efficiency'] / 100,
            sleep_score_delta=data.get('sleep_score_delta'), readiness_score_delta=data.get('readiness_score_delta'), relations=(relation,)),
            value_path='efficiency', original_unit='percent', formula='value / 100')
    for path, metric, unit, aggregation in (
        ('average_breath', 'respiratory_rate', 'breaths/min', 'mean'),
        ('average_heart_rate', 'heart_rate', 'bpm', 'mean'),
        ('lowest_heart_rate', 'heart_rate', 'bpm', 'minimum'),
        ('average_hrv', 'hrv', 'ms', 'mean')):
        observation(path, metric, unit, aggregation=aggregation, context='sleep')
    readiness = data.get('readiness')
    if isinstance(readiness, dict):
        add('readiness', 'recovery_assessment', RecoveryAssessment(scores=(_score(readiness, 'readiness'),),
            contributors=_contributors(readiness, _READINESS_CONTRIBUTORS, 'oura_readiness'), relations=(relation,)),
            paths=['readiness.score'] + ['readiness.contributors.' + key for key in _READINESS_CONTRIBUTORS])
        observation('readiness.temperature_deviation', 'temperature_deviation', 'degC', context='sleep')
        observation('readiness.temperature_trend_deviation', 'temperature_trend_deviation', 'degC', context='sleep')
    series('heart_rate', 'heart_rate', 'bpm', context='sleep')
    series('hrv', 'hrv', 'ms', context='sleep')
    categories('movement_30_sec', 'movement_class', dict(zip('1234', ('no_motion', 'restless', 'tossing_turning', 'active'))), 30, start)
    # Both primary resolutions retain their method; neither is added to episode totals.
    for path, interval in (('sleep_phase_30_sec', 30), ('sleep_phase_5_min', 300)):
        raw = data.get(path)
        mapping = dict(zip('1234', ('deep', 'light', 'rem', 'awake')))
        if not isinstance(raw, str) or any(c not in mapping for c in raw):
            continue
        position = 0
        for code, run in groupby(raw):
            count = sum(1 for _ in run)
            add(f'{path}:stage:{position}', 'sleep_stage_interval',
                SleepStageInterval(mapping[code], code, 'oura_' + path, position * interval, count * interval),
                begin=_shift(start, position * interval), finish=_shift(start, (position + count) * interval), paths=[path])
            position += count


def sleep_time(record):
    data = record.data
    add = record.add
    window = data.get('optimal_bedtime') or {}
    add('primary', 'sleep_recommendation', SleepRecommendation(data.get('status'), data.get('recommendation'), window.get('day_tz'), window.get('start_offset'), window.get('end_offset')))
