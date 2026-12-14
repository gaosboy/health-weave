"""Oura integration rules for measurements."""
from ....language.health.entities import HeartRate, WellbeingAssessment
from .builder import _instant


def heartrate(record):
    data = record.data
    if not isinstance(data.get('source'), str) or not data['source'].strip():
        raise ValueError('Invalid Oura heart rate source')
    record.add('point', 'heart_rate', HeartRate('point', data.get('bpm')),
               begin=_instant(data.get('timestamp')), finish=None,
               paths=['timestamp', 'bpm', 'source'], value_path='bpm', original_unit='bpm',
               evidence={'context': {'path': '/source', 'value': data.get('source')}})


def daily_spo2(record):
    add = record.add
    observation = record.observation
    observation('spo2_percentage.average', 'oxygen_saturation', 'ratio', context='calendar_day', factor=.01, original_unit='percent', formula='value / 100')
    observation('breathing_disturbance_index', 'breathing_disturbance_index', 'index', context='calendar_day')
    add('assessment', 'wellbeing_assessment', WellbeingAssessment('breathing'), paths=['spo2_percentage', 'breathing_disturbance_index'])


def daily_cardiovascular_age(record):
    observation = record.observation
    observation('vascular_age', 'cardiovascular_age', 'years', aggregation='point', context='calendar_day')
    observation('pulse_wave_velocity', 'pulse_wave_velocity', 'm/s', aggregation='point', context='calendar_day')


def vo2_max(record):
    observation = record.observation
    observation('vo2_max', 'vo2_max', 'mL/kg/min', aggregation='point')
