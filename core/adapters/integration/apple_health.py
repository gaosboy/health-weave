"""Projection rules for committed Apple Health channel trees."""
from dataclasses import fields, replace
from datetime import date, datetime
from hashlib import sha256
import json
from ...language.channel import entity_id

from ...language.health import entities as e
from ...language.integration import IntegrationResult

Q = 'HKQuantityTypeIdentifier'
C = 'HKCategoryTypeIdentifier'
H = 'HKCharacteristicTypeIdentifier'
PROFILE = {'Height': 'height_m', 'BodyMass': 'weight_kg', 'LeanBodyMass': 'lean_body_mass_kg',
           'BodyFatPercentage': 'body_fat_ratio', 'BodyMassIndex': 'body_mass_index',
           'WaistCircumference': 'waist_circumference_m'}
TRAITS = {'DateOfBirth': 'birth_date', 'BiologicalSex': 'biological_sex', 'BloodType': 'blood_type'}
QUANTITIES = dict(StepCount='count', ActiveEnergyBurned='kcal', BasalEnergyBurned='kcal',
                  DistanceWalkingRunning='m', HeartRate='count/min', RestingHeartRate='count/min',
                  WalkingHeartRateAverage='count/min', HeartRateVariabilitySDNN='ms',
                  OxygenSaturation='ratio', RespiratoryRate='count/min', BodyTemperature='degC',
                  **{name: e.PROFILE_UNITS[field] for name, field in PROFILE.items()})
FACTORS = {('cm', 'm'): .01, ('km', 'm'): 1000, ('in', 'm'): .0254, ('lb', 'kg'): .45359237,
           ('g', 'kg'): .001, ('%', 'ratio'): 1, ('min', 's'): 60, ('s', 'ms'): 1000,
           ('kJ', 'kcal'): 1/4.184, ('J', 'kcal'): 1/4184, ('count', 'h'): 1}


def convert(q, target):
    unit, value = q['unit'], q['value']
    if unit == target:
        return value
    if (unit, target) == ('degF', 'degC'):
        return (value-32)*5/9
    return value * FACTORS[unit, target]


def trait(name, record):
    data = record['data']
    value = data.get('value')
    state = data.get('state', 'explicit_null' if value is None else 'present')
    if state == 'null':
        state = 'explicit_null'
    if state != 'present':
        value = None
    elif name == 'DateOfBirth':
        value = date(value['year'], value['month'], value['day']).isoformat()
    elif type(value) is int:
        enums = (['female', 'male', 'other'] if name == 'BiologicalSex' else
                 ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'])
        if 1 <= value <= len(enums):
            value = enums[value-1]
        else:
            value, state = None, 'unknown'
    return e.ProfileField(TRAITS[name], value, record['observed_at'], state=state,
                          source_value=json.dumps(data.get('value')))


def pressure(revision, members):
    values, refs = [], []
    for role in ('Systolic', 'Diastolic'):
        name = Q + 'BloodPressure' + role
        matches = [m for m in members if m['type_identifier'] == name]
        if len(matches) != 1:
            return None
        m = matches[0]
        q = m.get('quantity') or m.get('sample', {}).get('data', {}).get('quantity')
        if not q or q['unit'] != 'mmHg':
            return None
        values.append(q['value'])
        refs.append(e.PressureMember(revision.upstream_id, m['uuid'].lower(), 'mmHg to mmHg', 'quantity.' + name))
    return e.BloodPressure(*values, *refs)


def measure(name, value, body, interval):
    statistic = body.get('statistic')
    if name == 'HeartRate':
        if statistic and interval:
            field = {'mean': 'mean_bpm', 'minimum': 'minimum_bpm', 'maximum': 'maximum_bpm',
                     'median': 'median_bpm'}[statistic]
            return e.HeartRate('window_summary', **{field: value})
        return e.HeartRate('interval_value' if interval else 'point', value)
    if name in ('WalkingHeartRateAverage', 'RestingHeartRate'):
        return e.HeartRateEstimate('resting' if name.startswith('Resting') else 'walking', value)
    if name == 'HeartRateVariabilitySDNN':
        return e.HeartRateVariability(value, 'sdnn')
    if name in ('OxygenSaturation', 'RespiratoryRate', 'BodyTemperature'):
        if (interval and not statistic) or body.get('deviation'):
            return None
        cls = dict(OxygenSaturation=e.OxygenSaturation, RespiratoryRate=e.RespiratoryRate,
                   BodyTemperature=e.BodyTemperature)[name]
        return cls(value, aggregation=statistic or 'point')
    if name in ('ActiveEnergyBurned', 'BasalEnergyBurned'):
        return e.EnergyExpenditure('active' if name.startswith('Active') else 'basal', value)
    return dict(StepCount=e.StepCount, Height=e.BodyHeight, BodyMass=e.BodyWeight,
                DistanceWalkingRunning=e.ActivityDistance)[name](value)


class AppleHealthIntegrator:
    source = 'apple_health'
    contract_version = '1'
    version = 'apple-health-1.0'
    identifiers = ([Q + name for name in QUANTITIES] + [H + name for name in TRAITS] +
                   [C+'SleepAnalysis', C+'MindfulSession', 'HKCorrelationTypeIdentifierBloodPressure',
                    'HKWorkoutTypeIdentifier', 'HKWorkout', 'HKActivitySummary'])

    def integrate(self, revision, context):
        r = revision.payload
        family, identifier = revision.resource.split('.', 1)
        rule = 'apple_health.' + family
        if r['operation'] == 'delete':
            return IntegrationResult(rule, '1', (), 'deleted')
        data = r['data']
        outputs, profile = [], []
        source = ((r.get('source_revision') or {}).get('source') or {}).get('bundle_identifier')
        # Limit evidence repeated in unified outputs. Full source trees stay encrypted in Link.
        source_size = len(json.dumps([source, r.get('device')]).encode())
        if source_size > 16384 and identifier in self.identifiers:
            raise ValueError('Source lineage exceeds projection budget')
        native = sha256(json.dumps([source, r.get('device')], sort_keys=True).encode()).hexdigest() if source else None

        def emit(payload, key='main', times=r, parent=None, path='data', units=None):
            if payload is None:
                return
            start = times['start_date']
            end = times.get('end_date', start)
            if datetime.fromisoformat(start) == datetime.fromisoformat(end):
                end = None
            entity = next(name for name, cls in e.ENTITY_TYPES.items() if cls is type(payload))
            states = {f.name: 'present' if getattr(payload, f.name) is not None else 'not_reported'
                      for f in fields(payload)}
            evidence = {}
            for field in states:
                conversion = (units or {}).get(field)
                location = path
                if isinstance(payload, (e.ActivityRingSummary, e.WorkoutSession)):
                    location = 'data.' + (field.rsplit('_', 1)[0] if conversion else field)
                    if field == 'timezone':
                        location = field
                    if field == 'activity':
                        location = 'data.activity_type'
                    if location.startswith('data.') and location[5:] in data and data[location[5:]] is None:
                        states[field] = 'explicit_null'
                elif isinstance(payload, e.BloodPressure):
                    role = field.split('_')[0]
                    location = 'data.members.' + getattr(payload, role).member_id
                    conversion = getattr(payload, role).conversion
                elif isinstance(payload, (e.Sleep, e.SleepStageInterval)):
                    location = 'data.value'
                    if field in ('duration_seconds', 'in_bed_seconds'):
                        location, conversion = 'start_date,end_date', 'elapsed seconds'
                evidence[field] = dict(path=location, conversion=conversion)
            lineage = dict(type_identifier=identifier, bundle_identifier=source, fields=evidence,
                           device=r.get('device'), child_key=key)
            outputs.append(e.Projection(key, entity, payload, start, end, r.get('report_day'), states,
                                        lineage, native_source=native, sleep_id=parent))

        if family == 'quantity' and identifier in {Q+n for n in QUANTITIES}:
            name = identifier[len(Q):]
            unit = QUANTITIES[name]
            series = data.get('series') if name == 'HeartRate' else None
            if series and (len(series) > 4096 or len(series) * source_size > 4 << 20):
                raise ValueError('Series exceeds projection budget')
            for i, item in enumerate(series or [r]):
                body = item if series else data
                q = body['quantity']
                if q['unit'] != unit and (q['unit'], unit) not in FACTORS and (q['unit'], unit) != ('degF', 'degC'):
                    continue
                value = convert(q, unit)
                if name in PROFILE and name not in ('Height', 'BodyMass'):
                    profile.append(e.ProfileField(PROFILE[name], value, r['end_date'], unit,
                                                  source_value=json.dumps(q)))
                    continue
                start = datetime.fromisoformat(item['start_date'])
                interval = datetime.fromisoformat(item.get('end_date', item['start_date'])) > start
                if not interval and name in ('StepCount', 'ActiveEnergyBurned', 'BasalEnergyBurned',
                                              'DistanceWalkingRunning'):
                    continue
                payload = measure(name, value, body, interval)
                units = {f.name: q['unit']+' to '+unit for f in fields(payload)
                         if type(getattr(payload, f.name)) in (float, int)} if payload else {}
                emit(payload, f'series.{i}' if series else 'main', item,
                     path=f'data.series[{i}].quantity' if series else 'data.quantity', units=units)
        elif family == 'characteristic' and identifier in {H+n for n in TRAITS}:
            profile.append(trait(identifier[len(H):], r))
        elif family == 'category' and identifier == C+'SleepAnalysis':
            seconds = (datetime.fromisoformat(r['end_date']) - datetime.fromisoformat(r['start_date'])).total_seconds()
            value = data['value']
            if seconds and value == 0:
                emit(e.Sleep('in_bed', data.get('kind', 'unknown'), seconds), 'bed',
                     units={'in_bed_seconds': 'end_date minus start_date in seconds'})
            elif seconds and 1 <= value <= 5:
                stage = ('', 'asleep_unspecified', 'awake', 'core', 'deep', 'rem')[value]
                parent = None
                if 'in_bed_uuid' in data:
                    bed = replace(revision, upstream_id=data['in_bed_uuid'].lower())
                    parent = entity_id(bed.account_id, bed.channel_record_id, 'bed')
                emit(e.SleepStageInterval(stage, str(value), 'healthkit', None, seconds), 'stage', parent=parent)
        elif family == 'category' and identifier == C+'MindfulSession':
            emit(e.MindfulnessSession('mindful'))
        elif family == 'correlation' and identifier == 'HKCorrelationTypeIdentifierBloodPressure':
            emit(pressure(revision, data['members']), path='data.members')
        elif family == 'workout' and identifier in ('HKWorkout', 'HKWorkoutTypeIdentifier'):
            values = {}
            units = {}
            for field, target in [('energy_kcal', 'kcal'), ('distance_m', 'm'), ('active_duration_seconds', 's')]:
                name = field.rsplit('_', 1)[0]
                if data.get(name) is not None:
                    values[field] = convert(data[name], target)
                    units[field] = data[name]['unit']+' to '+target
            emit(e.WorkoutSession(str(data['activity_type']), **values), units=units)
        elif family == 'activity_summary' and identifier == 'HKActivitySummary':
            values, units = {}, {}
            for field in fields(e.ActivityRingSummary)[2:]:
                name, suffix = field.name.rsplit('_', 1)
                if data.get(name) is not None:
                    target = dict(seconds='s', hours='h', kcal='kcal')[suffix]
                    values[field.name] = convert(data[name], target)
                    units[field.name] = data[name]['unit']+' to '+target
            emit(e.ActivityRingSummary(data['move_mode'], r['timezone'], **values), units=units)
        return IntegrationResult(rule, '1', tuple(outputs), 'mapped' if outputs or profile else 'channel_only',
                                 tuple(profile))
