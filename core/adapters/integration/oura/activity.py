"""Oura integration rules for activity."""
from ....language.health.entities import DailyActivity, NamedQuantity, WorkoutSession
from .builder import _ACTIVITY_CONTRIBUTORS, _contributors, _instant, _score


def daily_activity(record):
    data = record.data
    add = record.add
    series = record.series
    categories = record.categories
    quantities = []
    for key in ('average_met_minutes', 'high_activity_met_minutes', 'low_activity_met_minutes', 'medium_activity_met_minutes', 'sedentary_met_minutes',
                'high_activity_time', 'low_activity_time', 'medium_activity_time', 'non_wear_time', 'resting_time', 'sedentary_time',
                'inactivity_alerts', 'meters_to_target', 'target_calories', 'target_meters'):
        if data.get(key) is not None:
            unit = 's' if key.endswith('_time') else 'MET min' if 'met_minutes' in key else 'kcal' if key == 'target_calories' else 'count' if key == 'inactivity_alerts' else 'm'
            quantities.append(NamedQuantity(key, data[key], unit))
    add('primary', 'daily_activity', DailyActivity(
        steps=data.get('steps'), active_energy_kcal=data.get('active_calories'), total_energy_kcal=data.get('total_calories'),
        equivalent_walking_distance_m=data.get('equivalent_walking_distance'), scores=(_score(data, 'activity'),),
        contributors=_contributors(data, _ACTIVITY_CONTRIBUTORS, 'oura_activity'), quantities=tuple(quantities), day_boundary='oura_04:00'))
    series('met', 'metabolic_equivalent', 'MET')
    categories('class_5_min', 'activity_class', dict(zip('012345', ('non_wear', 'rest', 'inactive', 'low_activity', 'medium_activity', 'high_activity'))),
               300, _instant(data.get('timestamp')))


def workout(record):
    data = record.data
    add = record.add
    observation = record.observation
    add('primary', 'workout_session', WorkoutSession(data.get('activity', 'unknown'), energy_kcal=data.get('calories'), distance_m=data.get('distance'),
        intensity=data.get('intensity'), label=data.get('label'), recording_method=data.get('source')))
    observation('calories', 'active_energy', 'kcal', aggregation='interval_sum', context='workout')
    observation('distance', 'distance', 'm', aggregation='interval_sum', context='workout')
