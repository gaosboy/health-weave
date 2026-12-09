"""Synthetic mapper and three-platform public model regressions."""
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from core.language.health.entities import (
    Observation, Score, DailyActivity, PhysiologicalCycle, CategoryInterval,
    EntityRelation, SourceReference, SignalSeries, SignalSample, Projection,
    decode_payload, ENTITY_TYPES,
)
from core.adapters.link.oura.mapper import map_revision, MAPPING_INVENTORY, mapping_coverage
from core.adapters.merge.entities import compatible_group_key, select_group


def revision(resource, payload, **changes):
    values = dict(account_id='owner', connection_id='conn', resource=resource,
                  upstream_id=payload.get('id', 'natural-key'), revision_id=12,
                  revision=2, payload=payload, archive_id='archive', payload_hash='hash',
                  acquisition_sequence=9)
    values.update(changes)
    return SimpleNamespace(**values)


def candidate(payload, **changes):
    value = dict(account_id='owner', source='oura', connection_id='conn',
                 upstream_id='a', key='value', entity_type='observation', payload=payload,
                 acquisition_sequence=9, revision=2)
    value.update(changes)
    return value


class PublicEntitiesTests(unittest.TestCase):
    def test_signed_temperature_zero_and_metric_specific_validation(self):
        self.assertEqual(Observation('temperature_deviation', -0.4, 'degC').value, -0.4)
        self.assertEqual(Observation('step_count', 0, 'count', aggregation='interval_sum').value, 0)
        for args in [('oxygen_saturation', 1.1, 'ratio'), ('heart_rate', -1, 'bpm'),
                     ('heart_rate', float('nan'), 'bpm'), ('heart_rate', True, 'bpm'),
                     ('heart_rate', 60, 'ms')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                Observation(*args)

    def test_cycle_is_open_and_distinct_from_calendar_day(self):
        cycle = PhysiologicalCycle(steps=100, energy_kcal=1000, score=Score('whoop', 'strain', 12, maximum=21))
        self.assertIsNone(Projection('cycle', 'physiological_cycle', cycle).end)
        self.assertNotEqual(type(cycle), type(DailyActivity(steps=100)))
        self.assertEqual(cycle.score.system, 'whoop')
        pending = Score('whoop', 'recovery', None, state='pending')
        self.assertIsNone(pending.value)
        with self.assertRaises(ValueError):
            Score('whoop', 'recovery', 0, state='pending')

    def test_apple_in_bed_intervals_and_unresolved_relationships_roundtrip(self):
        category = CategoryInterval('sleep', 'in_bed', 'HKCategoryValueSleepAnalysisInBed', 'healthkit')
        relation = EntityRelation('part_of', SourceReference('whoop', 'cycle', 'opaque-cycle-id'))
        self.assertEqual(decode_payload('category_interval', asdict(category)), category)
        self.assertEqual(decode_payload('entity_relation', asdict(relation)), relation)
        self.assertIsNone(relation.target.entity_id)
        with self.assertRaises(ValueError):
            decode_payload('category_interval', {'domain': 'sleep', 'value': {'raw': 1}})

    def test_signal_payloads_are_typed_and_bounded(self):
        signal = SignalSeries('hrv', 'ms', 'sdnn', samples=(SignalSample(0, 20), SignalSample(1, None, state='explicit_null')))
        self.assertEqual(decode_payload('signal_series', asdict(signal)), signal)
        with self.assertRaises(ValueError):
            SignalSeries('heart_rate', 'bpm', samples=tuple(SignalSample(i, 60) for i in range(257)))
        with self.assertRaises(ValueError):
            SignalSample(0, {'raw': 'value'})


class OuraMappingTests(unittest.TestCase):
    def test_daily_zero_null_missing_and_native_score_do_not_become_physiology(self):
        mapped = map_revision(revision('daily_readiness', dict(id='r', day='2026-01-01', score=None,
                              contributors={'resting_heart_rate': 88}, temperature_deviation=-0.3)))
        assessment = next(p for p in mapped if p.entity_type == 'recovery_assessment')
        self.assertEqual(assessment.payload.scores[0].name, 'readiness')
        self.assertEqual(assessment.field_states['score'], 'explicit_null')
        self.assertEqual(assessment.field_states['temperature_trend_deviation'], 'not_reported')
        self.assertEqual(assessment.payload.contributors[0].name, 'resting_heart_rate')
        self.assertFalse(any(p.entity_type == 'observation' and p.payload.metric == 'resting_heart_rate' for p in mapped))
        temp = next(p for p in mapped if p.entity_type == 'observation')
        self.assertEqual(temp.payload.value, -0.3)
        self.assertEqual(temp.lineage['value']['path'], '/temperature_deviation')
        daily = map_revision(revision('daily_activity', dict(id='a', day='2026-01-01', steps=0)))[0]
        self.assertEqual(daily.payload.steps, 0)
        self.assertEqual(daily.field_states['steps'], 'present')
        self.assertIsNone(daily.start)

    def test_committed_revision_identity_and_corrected_times_have_stable_children(self):
        data = dict(id='w', day='2026-01-01', activity='running', calories=0, distance=5000,
                    start_datetime='2026-01-01T09:00:00+08:00', end_datetime='2026-01-01T10:00:00+08:00')
        first = map_revision(revision('workout', data))
        corrected = map_revision(revision('workout', dict(data, start_datetime='2026-01-01T08:55:00+08:00'), revision_id=13, revision=3))
        self.assertEqual([p.key for p in first], [p.key for p in corrected])
        self.assertEqual(first[0].payload.energy_kcal, 0)
        self.assertEqual(first[0].lineage['source']['revision_id'], 12)
        self.assertEqual(corrected[0].lineage['source']['revision_id'], 13)
        self.assertEqual(first[0].lineage['source']['archive_id'], 'archive')

    def test_sleep_maps_stages_physiology_and_bounded_signal_chunks(self):
        data = dict(id='sleep', day='2026-01-02', type='long_sleep', time_in_bed=900,
                    bedtime_start='2026-01-01T23:00:00+08:00', bedtime_end='2026-01-01T23:15:00+08:00',
                    average_hrv=30, efficiency=90, sleep_phase_30_sec='1124', movement_30_sec='1234',
                    heart_rate={'interval': 5, 'timestamp': '2026-01-01T23:00:00+08:00', 'items': [60, None] + [61]*299})
        result = map_revision(revision('sleep', data))
        self.assertTrue(any(p.entity_type == 'sleep_episode' and p.payload.kind == 'long_sleep' for p in result))
        hrv = next(p.payload for p in result if p.entity_type == 'observation' and p.payload.metric == 'hrv')
        self.assertEqual(hrv.method, 'oura_unknown')
        stages = [p for p in result if p.entity_type == 'sleep_stage_interval']
        self.assertEqual([(p.payload.stage, p.payload.duration_seconds) for p in stages], [('deep', 60), ('light', 30), ('awake', 30)])
        series = [p.payload for p in result if p.entity_type == 'signal_series' and p.payload.metric == 'heart_rate']
        self.assertEqual([len(s.samples) for s in series], [256, 45])
        self.assertEqual(series[0].samples[1].state, 'explicit_null')
        self.assertEqual(series[1].samples[0].offset_seconds, 1280)
        assessment = next(p.payload for p in result if p.entity_type == 'sleep_assessment')
        self.assertEqual(assessment.efficiency, .9)

    def test_unknown_encoding_is_channel_only_and_not_fabricated(self):
        result = map_revision(revision('sleep', dict(id='s', day='2026-01-01', sleep_phase_30_sec='19Z')))
        self.assertFalse(any(p.entity_type == 'sleep_stage_interval' for p in result))
        coverage = mapping_coverage('sleep', dict(sleep_phase_30_sec='19Z', new_sensor={'value': 1}))
        self.assertIn('sleep_phase_30_sec', coverage['channel_only'])
        self.assertIn('new_sensor', coverage['unknown'])

    def test_units_and_context_are_preserved(self):
        spo2 = map_revision(revision('daily_spo2', dict(id='o', day='2026-01-01', spo2_percentage={'average': 97.5})))[0]
        self.assertEqual(spo2.payload.value, .975)
        self.assertEqual(spo2.lineage['value']['formula'], 'value / 100')
        hr = map_revision(revision('heartrate', dict(timestamp='2026-01-01T00:00:00Z', bpm=60, source='rest')))[0]
        self.assertEqual(hr.payload.metric, 'heart_rate')
        self.assertEqual(hr.payload.context, 'rest')
        self.assertNotEqual(hr.payload.metric, 'resting_heart_rate')

    def test_all_resources_produce_validated_public_payloads_without_raw_escape_hatch(self):
        cases = {
            'daily_activity': {'steps': 0}, 'daily_sleep': {'score': 80}, 'sleep': {'type': 'long_sleep'},
            'daily_readiness': {'score': 75}, 'heartrate': {'bpm': 60, 'source': 'sleep'},
            'daily_spo2': {'spo2_percentage': {'average': 98}}, 'daily_cardiovascular_age': {'vascular_age': 30},
            'vO2_max': {'vo2_max': 45}, 'workout': {'activity': 'running'},
            'daily_stress': {'day_summary': 'restored'}, 'daily_resilience': {'level': 'strong', 'contributors': {'stress': 50}},
            'session': {'type': 'meditation', 'mood': 'good'}, 'tag': {'text': 'test', 'tags': ['tag_generic_nap']},
            'enhanced_tag': {'tag_type_code': 'nap', 'comment': 'test'}, 'rest_mode_period': {'episodes': [{'timestamp': '2026-01-01T00:00:00Z', 'tags': ['ill']}]},
            'sleep_time': {'optimal_bedtime': {'day_tz': 28800, 'start_offset': -3600, 'end_offset': 0}},
            'personal_info': {'age': 30, 'height': 1.7, 'weight': 60, 'email': 'private@example.invalid'},
            'ring_configuration': {'firmware_version': 'test', 'hardware_type': 'gen4'},
            'ring_battery_level': {'level': 0, 'charging': False},
        }
        self.assertEqual(len(cases), 19)
        for resource, data in cases.items():
            with self.subTest(resource=resource):
                results = map_revision(revision(resource, dict(id='synthetic', day='2026-01-01', timestamp='2026-01-01T00:00:00Z', **data)))
                self.assertTrue(results)
                for p in results:
                    self.assertIn(p.entity_type, ENTITY_TYPES)
                    self.assertTrue(is_dataclass(p.payload))
                    self.assertEqual(decode_payload(p.entity_type, asdict(p.payload)), p.payload)
                    self.assertNotIn('private@example.invalid', json.dumps(asdict(p.payload)))

    def test_inventory_classifies_every_snapshot_leaf_including_nested_fields(self):
        schema = json.loads((Path(__file__).parents[1] / 'docs/oura-api/openapi.json').read_text())['components']['schemas']
        def leaves(node, prefix='', seen=()):
            if '$ref' in node:
                name = node['$ref'].split('/')[-1]
                if name in seen:
                    return []
                return leaves(schema[name], prefix, seen + (name,))
            if 'anyOf' in node:
                concrete = next((v for v in node['anyOf'] if v.get('type') != 'null'), {})
                return leaves(concrete, prefix, seen)
            if node.get('type') == 'object':
                return [x for k, v in node.get('properties', {}).items() for x in leaves(v, f'{prefix}.{k}' if prefix else k, seen)]
            if node.get('type') == 'array':
                return leaves(node['items'], prefix + '[]', seen)
            return [prefix]
        for resource, inventory in MAPPING_INVENTORY.items():
            with self.subTest(resource=resource):
                paths = leaves(schema[inventory['schema']])
                self.assertEqual(set(paths), set(inventory['fields']))
                self.assertTrue(all(v['classification'] in ('mapped', 'channel_only', 'metadata') and v['reason'] for v in inventory['fields'].values()))

    def test_explicit_deleted_sleep_withdraws_all_projection_children(self):
        self.assertEqual(map_revision(revision('sleep', {'id': 's', 'type': 'deleted'})), ())


class EntityMergeTests(unittest.TestCase):
    def test_method_aggregation_and_cycle_context_prevent_conflation(self):
        variants = [Observation('hrv', 20, 'ms', method=m) for m in ('sdnn', 'rmssd', 'oura_unknown')]
        self.assertEqual(len({compatible_group_key(candidate(p)) for p in variants}), 3)
        self.assertNotEqual(compatible_group_key(candidate(Observation('step_count', 10, 'count', aggregation='interval_sum', context='cycle'))),
                            compatible_group_key(candidate(Observation('step_count', 10, 'count', aggregation='interval_sum', context='calendar_day'))))

    def test_source_event_identity_and_verified_import_dedup(self):
        p = Observation('heart_rate', 60, 'bpm')
        a, b = candidate(p), candidate(p, source='apple', connection_id='apple')
        self.assertNotEqual(compatible_group_key(a), compatible_group_key(b))
        a['origin_identity'] = b['origin_identity'] = ('oura', 'original-id', 'heart_rate')
        self.assertEqual(compatible_group_key(a), compatible_group_key(b))
        self.assertIs(select_group([b, a], SimpleNamespace(sources=('oura', 'apple'))), a)
        with self.assertRaises(ValueError):
            select_group([a, candidate(Observation('hrv', 20, 'ms'))])

class MappingSemanticRegressions(unittest.TestCase):
    def test_snapshot_and_reporting_times_are_not_invented_instants(self):
        from core.language.health.entities import Annotation
        p = map_revision(revision('enhanced_tag', dict(id='t', start_day='2026-01-01', start_time='2026-01-01T22:00:00', end_time='2026-01-01T23:00:00')))[0]
        self.assertIsNone(p.start)
        self.assertEqual(p.payload.local_start_time, '2026-01-01T22:00:00')
        self.assertEqual(p.payload.local_end_time, '2026-01-01T23:00:00')
        daily = map_revision(revision('daily_readiness', dict(id='r', day='2026-01-01', timestamp='2026-01-01T08:00:00+08:00', score=80)))[0]
        self.assertIsNone(daily.start)
        self.assertEqual(daily.lineage['source']['source_timestamp'], '2026-01-01T08:00:00+08:00')

    def test_field_lineage_uses_public_aliases_and_relation_targets_are_present(self):
        data = dict(id='w', day='2026-01-01', activity='running', calories=10, distance=100)
        result = map_revision(revision('workout', data))
        self.assertEqual(result[0].lineage['energy_kcal']['path'], '/calories')
        self.assertEqual(result[0].lineage['distance_m']['original_unit'], 'm')
        self.assertEqual(result[1].payload.relations[0].target.child_key, 'workout:primary')

    def test_profiles_and_series_validate_metric_and_time_semantics(self):
        from core.language.health.entities import HealthProfile, NamedQuantity
        for make in (lambda: HealthProfile(reported_age=-1), lambda: HealthProfile(birth_date='not-a-date'),
                     lambda: SignalSeries('hrv', 'bpm', 'sdnn'),
                     lambda: SignalSeries('oxygen_saturation', 'ratio', samples=(SignalSample(0, 2),)),
                     lambda: NamedQuantity('duration', -1, 's'),
                     lambda: Projection('profile', 'health_profile', HealthProfile(), start='2026-01-01T00:00:00')):
            with self.subTest(make=make), self.assertRaises(ValueError):
                make()

    def test_verified_origin_dedup_survives_different_mapper_child_names(self):
        p = Observation('heart_rate', 60, 'bpm')
        a = candidate(p, key='heartrate:bpm', origin_identity=('oura', 'original-id', 'bpm'))
        b = candidate(p, source='apple', key='HKQuantity:primary', origin_identity=('oura', 'original-id', 'bpm'))
        self.assertEqual(compatible_group_key(a), compatible_group_key(b))

    def test_nested_field_states_and_unknown_additive_fields_are_visible(self):
        p = map_revision(revision('daily_readiness', dict(id='r', contributors={'resting_heart_rate': None})))[0]
        self.assertEqual(p.field_states['contributors.resting_heart_rate'], 'explicit_null')
        self.assertEqual(p.field_states['contributors.hrv_balance'], 'not_reported')
        coverage = mapping_coverage('daily_readiness', {'contributors': {'new_score': 7}})
        self.assertIn('contributors.new_score', coverage['unknown'])

    def test_native_resilience_contributors_are_not_constrained_to_a_score_range(self):
        # Snapshot calls these numbers without a documented [0,100] range.
        p = map_revision(revision('daily_resilience', dict(id='r', level='strong', contributors={'stress': -0.2})))[0]
        self.assertEqual(p.payload.quantities[0].value, -0.2)
        self.assertEqual(p.payload.quantities[0].unit, 'oura_resilience_native')

class StableMergeIdentityTests(unittest.TestCase):
    def test_optional_scores_update_values_without_changing_source_event_identity(self):
        first = candidate(DailyActivity(steps=0), entity_type='daily_activity')
        later = candidate(DailyActivity(steps=10, scores=(Score('oura', 'activity', 80),)), entity_type='daily_activity')
        self.assertEqual(compatible_group_key(first), compatible_group_key(later))


class OriginProjectionTests(unittest.TestCase):
    def test_verified_origin_crosses_projection_boundary_as_typed_identity(self):
        from core.language.health.entities import OriginIdentity
        origin = OriginIdentity('oura', 'heartrate', 'original-id', 'bpm')
        p = Projection('bpm', 'observation', Observation('heart_rate', 60, 'bpm'), origin_identity=origin)
        self.assertEqual(asdict(p)['origin_identity']['upstream_id'], 'original-id')
        a = candidate(p.payload, origin_identity=origin)
        b = candidate(p.payload, source='apple', origin_identity=origin)
        self.assertEqual(compatible_group_key(a), compatible_group_key(b))
        with self.assertRaises(ValueError):
            Projection('bpm', 'observation', p.payload, origin_identity={'raw': 'payload'})

class MappingBudgetTests(unittest.TestCase):
    def test_alternating_stage_budget_fails_before_projection_construction(self):
        from unittest.mock import patch
        from core.language.models import HealthError
        data = dict(id='dense',day='2026-01-01',sleep_phase_30_sec='12'*2500)
        with patch('core.adapters.link.oura.mapper.Projection',side_effect=AssertionError('Preflight must reject before allocating projections')):
            with self.assertRaises(HealthError) as failure:
                map_revision(revision('sleep',data))
        self.assertEqual(failure.exception.code,'MAPPING_BUDGET')
        self.assertNotIn(data['sleep_phase_30_sec'],str(failure.exception))

    def test_numeric_series_budget_fails_before_allocating_samples(self):
        from unittest.mock import patch
        from core.language.models import HealthError
        data = dict(id='dense',day='2026-01-01',heart_rate={'interval':1,'timestamp':'2026-01-01T00:00:00Z','items':[60]*100000})
        with patch('core.adapters.link.oura.mapper.SignalSample',side_effect=AssertionError('Oversized series must not materialize samples')):
            with self.assertRaises(HealthError) as failure:
                map_revision(revision('sleep',data))
        self.assertEqual(failure.exception.code,'MAPPING_BUDGET')

    def test_coverage_traversal_is_constant_per_revision_in_serial_mapping(self):
        import threading
        from unittest.mock import patch
        from core.adapters.link.oura import mapper
        original = mapper.mapping_coverage
        traversals = []
        calling_thread = threading.get_ident()
        def bounded_coverage(resource,payload):
            traversals.append(threading.get_ident())
            if len(traversals)>1:
                raise AssertionError('Coverage must be computed once per revision')
            return original(resource,payload)
        with patch.object(mapper,'mapping_coverage',side_effect=bounded_coverage):
            result = map_revision(revision('sleep',dict(id='s',sleep_phase_30_sec='12'*120)))
        self.assertEqual(len(result),241)
        self.assertEqual(traversals,[calling_thread])


class NormalRecordBudgetTests(unittest.TestCase):
    def test_full_day_supported_signal_resolutions_map_without_truncation(self):
        payload = dict(id='normal-long-sleep',day='2026-01-02',
                       bedtime_start='2026-01-01T00:00:00Z',bedtime_end='2026-01-02T00:00:00Z',
                       sleep_phase_30_sec='12'*1440,sleep_phase_5_min='34'*144,
                       movement_30_sec='1234'*720,
                       heart_rate={'interval':300,'timestamp':'2026-01-01T00:00:00Z','items':[60]*288})
        mapped = map_revision(revision('sleep',payload))
        stages = [p for p in mapped if p.entity_type == 'sleep_stage_interval']
        series = [p for p in mapped if p.entity_type == 'signal_series']
        self.assertEqual(len(stages),3168)
        self.assertEqual(sum(len(p.payload.samples) for p in series),3168)
        self.assertEqual(stages[-1].end,'2026-01-02T00:00:00+00:00')


class ProjectionBudgetAccountingTests(unittest.TestCase):
    def test_preflight_includes_fixed_parent_and_assessment_projections(self):
        from core.adapters.link.oura import mapper
        from unittest.mock import patch
        from core.language.models import HealthError
        with patch.object(mapper,'MAX_PROJECTIONS',4):
            self.assertEqual(len(map_revision(revision('sleep',{'id':'s','sleep_phase_30_sec':'121'}))),4)
            with patch.object(mapper,'Projection',side_effect=AssertionError('Parent must fit the preflight budget too')):
                with self.assertRaises(HealthError) as failure:
                    map_revision(revision('sleep',{'id':'s','sleep_phase_30_sec':'121','efficiency':90}))
            self.assertEqual(failure.exception.code,'MAPPING_BUDGET')


if __name__ == '__main__':
    unittest.main()
