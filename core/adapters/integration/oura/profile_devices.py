"""Oura integration rules for profile and devices."""
from ....language.health.entities import DeviceObservation, DeviceSnapshot, HealthProfile
from .builder import _instant


def personal_info(record):
    data = record.data
    add = record.add
    add('primary', 'health_profile', HealthProfile(data.get('age'), data.get('biological_sex'), data.get('height'), data.get('weight')))


def ring_configuration(record):
    data = record.data
    revision = record.revision
    add = record.add
    add('primary', 'device_snapshot', DeviceSnapshot(data.get('id', revision.upstream_id), hardware=data.get('hardware_type'), firmware=data.get('firmware_version'),
        color=data.get('color'), design=data.get('design'), size=data.get('size'), setup_at=data.get('set_up_at')))


def ring_battery_level(record):
    data = record.data
    add = record.add
    level = data.get('level')
    if isinstance(level, bool):
        raise ValueError('Invalid battery quantity')
    add('primary', 'device_observation', DeviceObservation(None if level is None else level / 100, data.get('charging'), data.get('in_charger')),
        begin=_instant(data.get('timestamp')), finish=None, value_path='level', original_unit='percent', formula='value / 100')
