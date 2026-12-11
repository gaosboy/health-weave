"""Oura integration rules for assessments."""
from ....language.health.entities import NamedQuantity, RecoveryAssessment, WellbeingAssessment
from .builder import _READINESS_CONTRIBUTORS, _contributors, _score


def daily_readiness(record):
    data = record.data
    add = record.add
    observation = record.observation
    add('primary', 'recovery_assessment', RecoveryAssessment(scores=(_score(data, 'readiness'),), contributors=_contributors(data, _READINESS_CONTRIBUTORS, 'oura_readiness')))
    observation('temperature_deviation', 'temperature_deviation', 'degC', context='calendar_day')
    observation('temperature_trend_deviation', 'temperature_trend_deviation', 'degC', context='calendar_day')


def daily_stress(record):
    data = record.data
    add = record.add
    quantities = tuple(NamedQuantity(key, data[key], 's') for key in ('recovery_high', 'stress_high') if data.get(key) is not None)
    add('primary', 'wellbeing_assessment', WellbeingAssessment('stress', category=data.get('day_summary'), quantities=quantities))


def daily_resilience(record):
    data = record.data
    add = record.add
    contributors = data.get('contributors') or {}
    quantities = tuple(NamedQuantity(key, contributors[key], 'oura_resilience_native') for key in ('sleep_recovery', 'daytime_recovery', 'stress') if contributors.get(key) is not None)
    add('primary', 'wellbeing_assessment', WellbeingAssessment('resilience', category=data.get('level'), quantities=quantities))
