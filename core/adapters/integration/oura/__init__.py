"""Oura integrator. Dispatch one committed source revision to its rule."""
from ....language.integration import IntegrationResult
from ....language.models import HealthError
from . import activity, assessments, events, measurements, profile_devices, sleep
from .builder import RecordBuilder


_RULES = {
    'daily_activity': activity.daily_activity,
    'workout': activity.workout,
    'daily_sleep': sleep.daily_sleep,
    'sleep': sleep.sleep,
    'sleep_time': sleep.sleep_time,
    'heartrate': measurements.heartrate,
    'daily_spo2': measurements.daily_spo2,
    'daily_cardiovascular_age': measurements.daily_cardiovascular_age,
    'vO2_max': measurements.vo2_max,
    'daily_readiness': assessments.daily_readiness,
    'daily_stress': assessments.daily_stress,
    'daily_resilience': assessments.daily_resilience,
    'session': events.session,
    'tag': events.tag,
    'rest_mode_period': events.rest_mode_period,
    'personal_info': profile_devices.personal_info,
    'ring_configuration': profile_devices.ring_configuration,
    'ring_battery_level': profile_devices.ring_battery_level,
    'enhanced_tag': events.tag,
}


class OuraIntegrator:
    contract_version = '1'
    source = 'oura'
    version = '2'

    def integrate(self, revision, context):
        resource = revision.resource
        if resource not in _RULES or not isinstance(revision.payload, dict):
            raise HealthError('OURA_INTEGRATION_UNSUPPORTED', 'Unsupported Oura channel record')
        if resource == 'sleep' and revision.payload.get('type') == 'deleted':
            return IntegrationResult(resource, self.version, (), 'deleted')
        record = RecordBuilder(revision)
        _RULES[resource](record)
        outputs = tuple(record.result)
        return IntegrationResult(resource, self.version, outputs, 'mapped' if outputs else 'channel_only')
