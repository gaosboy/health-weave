"""Oura event samples and sleep-window physiology."""
from dataclasses import asdict, replace
from math import isfinite

from ....language.health.entities import EntityRelation, HeartRate, HeartRateEstimate
from .builder import _instant, _shift


def sample_points(record):
    raw = record.data.get('heart_rate')
    if raw is None:
        return
    if not isinstance(raw, dict) or not isinstance(raw.get('items'), list):
        raise ValueError('Invalid Oura heart rate samples')
    interval = raw.get('interval')
    if (type(interval) not in (int, float) or not isfinite(interval) or interval <= 0
            or not isinstance(raw.get('timestamp'), str) or not _instant(raw['timestamp'])):
        raise ValueError('Invalid Oura heart rate timing')
    for index, bpm in enumerate(raw['items']):
        if bpm is None:
            continue
        record.add(f'heart_rate:point:{index}', 'heart_rate', HeartRate('point', bpm),
                   begin=_shift(raw['timestamp'], interval * index), finish=None,
                   paths=['heart_rate.timestamp', 'heart_rate.interval', 'heart_rate.items'],
                   value_path=f'heart_rate.items.{index}', original_unit='bpm',
                   evidence={'parent': asdict(record.parent), 'index': index,
                             'sample_start': raw['timestamp'], 'interval_seconds': interval})


def sleep_statistics(record):
    mean = record.data.get('average_heart_rate')
    minimum = record.data.get('lowest_heart_rate')
    if mean is None and minimum is None:
        return
    bounds = ['bedtime_start', 'bedtime_end']
    child = 'heart_rate:summary'
    record.add(child, 'heart_rate', HeartRate('window_summary', mean_bpm=mean, minimum_bpm=minimum),
               paths=bounds + ['average_heart_rate', 'lowest_heart_rate'],
               evidence={'parent': asdict(record.parent)})
    if minimum is not None and record.data.get('type') == 'long_sleep':
        summary = replace(record.parent, child_key=f'{record.resource}:{child}')
        links = (record.relation, EntityRelation('derived_from', summary))
        record.add('heart_rate:resting', 'heart_rate_estimate',
                   HeartRateEstimate('resting', minimum, relations=links),
                   paths=bounds + ['type', 'lowest_heart_rate'],
                   value_path='lowest_heart_rate', original_unit='bpm',
                   formula='resting bpm = lowest_heart_rate when type = long_sleep')
