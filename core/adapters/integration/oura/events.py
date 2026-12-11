"""Oura integration rules for events."""
from ....language.health.entities import Annotation, MindfulnessSession, RestEpisode, RestPeriod
from .builder import _instant


def session(record):
    data = record.data
    add = record.add
    series = record.series
    add('primary', 'mindfulness_session', MindfulnessSession(data.get('type', 'unknown'), mood=data.get('mood')))
    series('heart_rate', 'heart_rate', 'bpm', context='mindfulness')
    series('heart_rate_variability', 'hrv', 'ms', context='mindfulness')
    series('motion_count', 'motion_count', 'count', context='mindfulness')


def tag(record):
    data = record.data
    resource = record.resource
    start = record.start
    add = record.add
    codes = tuple(data.get('tags') or ()) if resource == 'tag' else (() if data.get('tag_type_code') is None else (data['tag_type_code'],))
    add('primary', 'annotation', Annotation(codes, text=data.get('text'), comment=data.get('comment'), custom_name=data.get('custom_name'), end_date=data.get('end_day'), local_start_time=data.get('start_time'), local_end_time=data.get('end_time')),
        begin=start if resource == 'enhanced_tag' else _instant(data.get('timestamp')))


def rest_mode_period(record):
    data = record.data
    add = record.add
    episodes = tuple(RestEpisode(item['timestamp'], tuple(item.get('tags') or ())) for item in data.get('episodes', ()))
    add('primary', 'rest_period', RestPeriod(data.get('start_day'), data.get('end_day'), episodes))
