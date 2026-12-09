"""Private typed resource decoders for Oura snapshot 1.43 / API 2.0.

Shape descriptors are extracted from the preserved local OpenAPI snapshot
(SHA256 235e5f2f762756fc37ea24a894d184a4cdb92743c7d2b909b13ace924bd8a73d).
Known fields validate recursively without discarding absent/null or future fields.
Enums deliberately validate underlying types, preserving additive enum values.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from copy import deepcopy
import hashlib
import json
import math
from ....language.models import HealthError, instant

SCHEMA_VERSION = "oura-1.43"
RESOURCE_SCHEMAS = {'daily_activity': 'PublicDailyActivity',
 'daily_cardiovascular_age': 'PublicDailyCardiovascularAge',
 'daily_readiness': 'PublicDailyReadiness',
 'daily_resilience': 'DailyResilienceModel',
 'daily_sleep': 'PublicDailySleep',
 'daily_spo2': 'PublicDailySpO2',
 'daily_stress': 'PublicDailyStress',
 'enhanced_tag': 'EnhancedTagModel',
 'heartrate': 'PublicHeartRateRow',
 'personal_info': 'PersonalInfoResponse',
 'rest_mode_period': 'PublicRestModePeriod',
 'ring_battery_level': 'PublicRingBatteryLevelRow',
 'ring_configuration': 'PublicRingConfiguration',
 'session': 'PublicSession',
 'sleep': 'PublicModifiedSleepModel',
 'sleep_time': 'PublicSleepTime',
 'tag': 'TagModel',
 'vO2_max': 'PublicVO2Max',
 'workout': 'PublicWorkout'}
SCHEMAS = {'Array_Union_float__NoneType__Bits64_': {'items': {'anyOf': [{'type': 'number'}, {'type': 'null'}]},
                                          'type': 'array'},
 'DailyResilienceModel': {'properties': {'contributors': {'$ref': '#/components/schemas/ResilienceContributors'},
                                         'day': {'type': 'string'},
                                         'id': {'type': 'string'},
                                         'level': {'$ref': '#/components/schemas/LongTermResilienceLevel'}},
                          'required': ['id', 'day', 'contributors', 'level'],
                          'type': 'object'},
 'EnhancedTagModel': {'properties': {'comment': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                     'custom_name': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                     'end_day': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                     'end_time': {'anyOf': [{'$ref': '#/components/schemas/LocalDateTime'},
                                                            {'type': 'null'}]},
                                     'id': {'type': 'string'},
                                     'start_day': {'type': 'string'},
                                     'start_time': {'$ref': '#/components/schemas/LocalDateTime'},
                                     'tag_type_code': {'anyOf': [{'type': 'string'}, {'type': 'null'}]}},
                      'required': ['id', 'start_time', 'start_day'],
                      'type': 'object'},
 'ISODate': {'type': 'string'},
 'LocalDateTime': {'type': 'string'},
 'LocalizedDateTime': {'type': 'string'},
 'LongTermResilienceLevel': {'enum': ['limited', 'adequate', 'solid', 'strong', 'exceptional'],
                             'type': 'string'},
 'PersonalInfoResponse': {'properties': {'age': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                         'biological_sex': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                         'email': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                         'height': {'anyOf': [{'type': 'number'}, {'type': 'null'}]},
                                         'id': {'type': 'string'},
                                         'weight': {'anyOf': [{'type': 'number'}, {'type': 'null'}]}},
                          'required': ['id'],
                          'type': 'object'},
 'PublicActivityContributors': {'properties': {'meet_daily_targets': {'anyOf': [{'type': 'integer'},
                                                                                {'type': 'null'}]},
                                               'move_every_hour': {'anyOf': [{'type': 'integer'},
                                                                             {'type': 'null'}]},
                                               'recovery_time': {'anyOf': [{'type': 'integer'},
                                                                           {'type': 'null'}]},
                                               'stay_active': {'anyOf': [{'type': 'integer'},
                                                                         {'type': 'null'}]},
                                               'training_frequency': {'anyOf': [{'type': 'integer'},
                                                                                {'type': 'null'}]},
                                               'training_volume': {'anyOf': [{'type': 'integer'},
                                                                             {'type': 'null'}]}},
                                'type': 'object'},
 'PublicDailyActivity': {'properties': {'active_calories': {'type': 'integer'},
                                        'average_met_minutes': {'type': 'number'},
                                        'class_5_min': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                        'contributors': {'$ref': '#/components/schemas/PublicActivityContributors'},
                                        'day': {'$ref': '#/components/schemas/ISODate'},
                                        'equivalent_walking_distance': {'type': 'integer'},
                                        'high_activity_met_minutes': {'type': 'integer'},
                                        'high_activity_time': {'type': 'integer'},
                                        'id': {'type': 'string'},
                                        'inactivity_alerts': {'type': 'integer'},
                                        'low_activity_met_minutes': {'type': 'integer'},
                                        'low_activity_time': {'type': 'integer'},
                                        'medium_activity_met_minutes': {'type': 'integer'},
                                        'medium_activity_time': {'type': 'integer'},
                                        'met': {'$ref': '#/components/schemas/PublicSample'},
                                        'meters_to_target': {'type': 'integer'},
                                        'non_wear_time': {'type': 'integer'},
                                        'resting_time': {'type': 'integer'},
                                        'score': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                        'sedentary_met_minutes': {'type': 'integer'},
                                        'sedentary_time': {'type': 'integer'},
                                        'steps': {'type': 'integer'},
                                        'target_calories': {'type': 'integer'},
                                        'target_meters': {'type': 'integer'},
                                        'timestamp': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                        'total_calories': {'type': 'integer'}},
                         'required': ['id',
                                      'active_calories',
                                      'average_met_minutes',
                                      'contributors',
                                      'day',
                                      'equivalent_walking_distance',
                                      'high_activity_met_minutes',
                                      'high_activity_time',
                                      'inactivity_alerts',
                                      'low_activity_met_minutes',
                                      'low_activity_time',
                                      'medium_activity_met_minutes',
                                      'medium_activity_time',
                                      'met',
                                      'meters_to_target',
                                      'non_wear_time',
                                      'resting_time',
                                      'sedentary_met_minutes',
                                      'sedentary_time',
                                      'steps',
                                      'target_calories',
                                      'target_meters',
                                      'timestamp',
                                      'total_calories'],
                         'type': 'object'},
 'PublicDailyCardiovascularAge': {'properties': {'day': {'$ref': '#/components/schemas/ISODate'},
                                                 'id': {'type': 'string'},
                                                 'pulse_wave_velocity': {'anyOf': [{'type': 'number'},
                                                                                   {'type': 'null'}]},
                                                 'vascular_age': {'anyOf': [{'type': 'integer'},
                                                                            {'type': 'null'}]}},
                                  'required': ['id', 'day'],
                                  'type': 'object'},
 'PublicDailyReadiness': {'properties': {'contributors': {'$ref': '#/components/schemas/PublicReadinessContributors'},
                                         'day': {'$ref': '#/components/schemas/ISODate'},
                                         'id': {'type': 'string'},
                                         'score': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                         'temperature_deviation': {'anyOf': [{'type': 'number'},
                                                                             {'type': 'null'}]},
                                         'temperature_trend_deviation': {'anyOf': [{'type': 'number'},
                                                                                   {'type': 'null'}]},
                                         'timestamp': {'$ref': '#/components/schemas/LocalizedDateTime'}},
                          'required': ['id', 'contributors', 'day', 'timestamp'],
                          'type': 'object'},
 'PublicDailySleep': {'properties': {'contributors': {'$ref': '#/components/schemas/PublicSleepContributors'},
                                     'day': {'$ref': '#/components/schemas/ISODate'},
                                     'id': {'type': 'string'},
                                     'score': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                     'timestamp': {'$ref': '#/components/schemas/LocalizedDateTime'}},
                      'required': ['id', 'contributors', 'day', 'timestamp'],
                      'type': 'object'},
 'PublicDailySpO2': {'properties': {'breathing_disturbance_index': {'anyOf': [{'type': 'integer'},
                                                                              {'type': 'null'}]},
                                    'day': {'$ref': '#/components/schemas/ISODate'},
                                    'id': {'type': 'string'},
                                    'spo2_percentage': {'anyOf': [{'$ref': '#/components/schemas/PublicSpo2AggregatedValues'},
                                                                  {'type': 'null'}]}},
                     'required': ['id', 'day'],
                     'type': 'object'},
 'PublicDailyStress': {'properties': {'day': {'$ref': '#/components/schemas/ISODate'},
                                      'day_summary': {'anyOf': [{'$ref': '#/components/schemas/PublicDailyStressSummary'},
                                                                {'type': 'null'}]},
                                      'id': {'type': 'string'},
                                      'recovery_high': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                      'stress_high': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]}},
                       'required': ['id', 'day'],
                       'type': 'object'},
 'PublicDailyStressSummary': {'enum': ['restored', 'normal', 'stressful'], 'type': 'string'},
 'PublicHeartRateRow': {'properties': {'bpm': {'type': 'integer'},
                                       'source': {'$ref': '#/components/schemas/PublicHeartRateSource'},
                                       'timestamp': {'$ref': '#/components/schemas/UtcDateTime'},
                                       'timestamp_unix': {'type': 'integer'}},
                        'required': ['timestamp', 'timestamp_unix', 'bpm', 'source'],
                        'type': 'object'},
 'PublicHeartRateSource': {'enum': ['awake', 'workout', 'rest', 'sleep', 'live', 'session'],
                           'type': 'string'},
 'PublicModifiedSleepModel': {'properties': {'app_sleep_phase_5_min': {'anyOf': [{'type': 'string'},
                                                                                 {'type': 'null'}]},
                                             'average_breath': {'anyOf': [{'type': 'number'},
                                                                          {'type': 'null'}]},
                                             'average_heart_rate': {'anyOf': [{'type': 'number'},
                                                                              {'type': 'null'}]},
                                             'average_hrv': {'anyOf': [{'type': 'integer'},
                                                                       {'type': 'null'}]},
                                             'awake_time': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                             'bedtime_end': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                             'bedtime_start': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                             'day': {'$ref': '#/components/schemas/ISODate'},
                                             'deep_sleep_duration': {'anyOf': [{'type': 'integer'},
                                                                               {'type': 'null'}]},
                                             'efficiency': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                             'heart_rate': {'anyOf': [{'$ref': '#/components/schemas/PublicSample'},
                                                                      {'type': 'null'}]},
                                             'hrv': {'anyOf': [{'$ref': '#/components/schemas/PublicSample'},
                                                               {'type': 'null'}]},
                                             'id': {'type': 'string'},
                                             'latency': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                             'light_sleep_duration': {'anyOf': [{'type': 'integer'},
                                                                                {'type': 'null'}]},
                                             'low_battery_alert': {'type': 'boolean'},
                                             'lowest_heart_rate': {'anyOf': [{'type': 'integer'},
                                                                             {'type': 'null'}]},
                                             'movement_30_sec': {'anyOf': [{'type': 'string'},
                                                                           {'type': 'null'}]},
                                             'period': {'type': 'integer'},
                                             'readiness': {'anyOf': [{'$ref': '#/components/schemas/PublicReadiness'},
                                                                     {'type': 'null'}]},
                                             'readiness_score_delta': {'anyOf': [{'type': 'integer'},
                                                                                 {'type': 'null'}]},
                                             'rem_sleep_duration': {'anyOf': [{'type': 'integer'},
                                                                              {'type': 'null'}]},
                                             'restless_periods': {'anyOf': [{'type': 'integer'},
                                                                            {'type': 'null'}]},
                                             'ring_id': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                             'sleep_algorithm_version': {'anyOf': [{'$ref': '#/components/schemas/PublicSleepAlgorithmVersion'},
                                                                                   {'type': 'null'}]},
                                             'sleep_analysis_reason': {'anyOf': [{'$ref': '#/components/schemas/PublicSleepAnalysisReason'},
                                                                                 {'type': 'null'}]},
                                             'sleep_phase_30_sec': {'anyOf': [{'type': 'string'},
                                                                              {'type': 'null'}]},
                                             'sleep_phase_5_min': {'anyOf': [{'type': 'string'},
                                                                             {'type': 'null'}]},
                                             'sleep_score_delta': {'anyOf': [{'type': 'integer'},
                                                                             {'type': 'null'}]},
                                             'time_in_bed': {'type': 'integer'},
                                             'total_sleep_duration': {'anyOf': [{'type': 'integer'},
                                                                                {'type': 'null'}]},
                                             'type': {'anyOf': [{'$ref': '#/components/schemas/PublicSleepType'},
                                                                {'type': 'null'}]}},
                              'required': ['id',
                                           'bedtime_end',
                                           'bedtime_start',
                                           'day',
                                           'low_battery_alert',
                                           'period',
                                           'time_in_bed'],
                              'type': 'object'},
 'PublicMomentMood': {'enum': ['bad', 'worse', 'same', 'good', 'great'], 'type': 'string'},
 'PublicMomentType': {'enum': ['breathing', 'meditation', 'nap', 'relaxation', 'rest', 'body_status'],
                      'type': 'string'},
 'PublicReadiness': {'properties': {'contributors': {'$ref': '#/components/schemas/PublicReadinessContributors'},
                                    'score': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                    'temperature_deviation': {'anyOf': [{'type': 'number'},
                                                                        {'type': 'null'}]},
                                    'temperature_trend_deviation': {'anyOf': [{'type': 'number'},
                                                                              {'type': 'null'}]}},
                     'required': ['contributors'],
                     'type': 'object'},
 'PublicReadinessContributors': {'properties': {'activity_balance': {'anyOf': [{'type': 'integer'},
                                                                               {'type': 'null'}]},
                                                'body_temperature': {'anyOf': [{'type': 'integer'},
                                                                               {'type': 'null'}]},
                                                'hrv_balance': {'anyOf': [{'type': 'integer'},
                                                                          {'type': 'null'}]},
                                                'previous_day_activity': {'anyOf': [{'type': 'integer'},
                                                                                    {'type': 'null'}]},
                                                'previous_night': {'anyOf': [{'type': 'integer'},
                                                                             {'type': 'null'}]},
                                                'recovery_index': {'anyOf': [{'type': 'integer'},
                                                                             {'type': 'null'}]},
                                                'resting_heart_rate': {'anyOf': [{'type': 'integer'},
                                                                                 {'type': 'null'}]},
                                                'sleep_balance': {'anyOf': [{'type': 'integer'},
                                                                            {'type': 'null'}]},
                                                'sleep_regularity': {'anyOf': [{'type': 'integer'},
                                                                               {'type': 'null'}]}},
                                 'type': 'object'},
 'PublicRestModeEpisode': {'properties': {'tags': {'items': {'type': 'string'}, 'type': 'array'},
                                          'timestamp': {'$ref': '#/components/schemas/LocalizedDateTime'}},
                           'required': ['tags', 'timestamp'],
                           'type': 'object'},
 'PublicRestModePeriod': {'properties': {'end_day': {'anyOf': [{'$ref': '#/components/schemas/ISODate'},
                                                               {'type': 'null'}]},
                                         'end_time': {'anyOf': [{'$ref': '#/components/schemas/LocalizedDateTime'},
                                                                {'type': 'null'}]},
                                         'episodes': {'items': {'$ref': '#/components/schemas/PublicRestModeEpisode'},
                                                      'type': 'array'},
                                         'id': {'type': 'string'},
                                         'start_day': {'$ref': '#/components/schemas/ISODate'},
                                         'start_time': {'anyOf': [{'$ref': '#/components/schemas/LocalizedDateTime'},
                                                                  {'type': 'null'}]}},
                          'required': ['id', 'episodes', 'start_day'],
                          'type': 'object'},
 'PublicRingBatteryLevelRow': {'properties': {'charging': {'anyOf': [{'type': 'boolean'}, {'type': 'null'}]},
                                              'in_charger': {'anyOf': [{'type': 'boolean'},
                                                                       {'type': 'null'}]},
                                              'level': {'type': 'integer'},
                                              'timestamp': {'$ref': '#/components/schemas/UtcDateTime'},
                                              'timestamp_unix': {'type': 'integer'}},
                               'required': ['timestamp', 'timestamp_unix', 'level'],
                               'type': 'object'},
 'PublicRingColor': {'enum': ['brushed_silver',
                              'glossy_black',
                              'glossy_gold',
                              'glossy_white',
                              'gucci',
                              'matt_gold',
                              'rose',
                              'silver',
                              'stealth_black',
                              'titanium',
                              'titanium_and_gold',
                              'cloud',
                              'petal',
                              'midnight',
                              'tide',
                              'deep_rose'],
                     'type': 'string'},
 'PublicRingConfiguration': {'properties': {'color': {'anyOf': [{'$ref': '#/components/schemas/PublicRingColor'},
                                                                {'type': 'null'}]},
                                            'design': {'anyOf': [{'$ref': '#/components/schemas/PublicRingDesign'},
                                                                 {'type': 'null'}]},
                                            'firmware_version': {'anyOf': [{'type': 'string'},
                                                                           {'type': 'null'}]},
                                            'hardware_type': {'anyOf': [{'$ref': '#/components/schemas/PublicRingHardwareType'},
                                                                        {'type': 'null'}]},
                                            'id': {'type': 'string'},
                                            'set_up_at': {'anyOf': [{'$ref': '#/components/schemas/UtcDateTime'},
                                                                    {'type': 'null'}]},
                                            'size': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]}},
                             'required': ['id'],
                             'type': 'object'},
 'PublicRingDesign': {'enum': ['heritage', 'balance', 'balance_diamond', 'horizon', 'ceramic'],
                      'type': 'string'},
 'PublicRingHardwareType': {'enum': ['gen1', 'gen2', 'gen2m', 'gen3', 'gen4', 'or5'], 'type': 'string'},
 'PublicSample': {'properties': {'interval': {'type': 'number'},
                                 'items': {'$ref': '#/components/schemas/Array_Union_float__NoneType__Bits64_'},
                                 'timestamp': {'$ref': '#/components/schemas/LocalizedDateTime'}},
                  'required': ['interval', 'items', 'timestamp'],
                  'type': 'object'},
 'PublicSession': {'properties': {'day': {'$ref': '#/components/schemas/ISODate'},
                                  'end_datetime': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                  'heart_rate': {'anyOf': [{'$ref': '#/components/schemas/PublicSample'},
                                                           {'type': 'null'}]},
                                  'heart_rate_variability': {'anyOf': [{'$ref': '#/components/schemas/PublicSample'},
                                                                       {'type': 'null'}]},
                                  'id': {'type': 'string'},
                                  'mood': {'anyOf': [{'$ref': '#/components/schemas/PublicMomentMood'},
                                                     {'type': 'null'}]},
                                  'motion_count': {'anyOf': [{'$ref': '#/components/schemas/PublicSample'},
                                                             {'type': 'null'}]},
                                  'start_datetime': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                  'type': {'$ref': '#/components/schemas/PublicMomentType'}},
                   'required': ['id', 'day', 'end_datetime', 'start_datetime', 'type'],
                   'type': 'object'},
 'PublicSleepAlgorithmVersion': {'enum': ['v1', 'v2'], 'type': 'string'},
 'PublicSleepAnalysisReason': {'enum': ['foreground_sleep_analysis',
                                        'bedtime_edit',
                                        'background_sleep_analysis',
                                        'background_created_foreground_updated'],
                               'type': 'string'},
 'PublicSleepContributors': {'properties': {'deep_sleep': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                            'efficiency': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                            'latency': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                            'rem_sleep': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                            'restfulness': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                            'timing': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                                            'total_sleep': {'anyOf': [{'type': 'integer'},
                                                                      {'type': 'null'}]}},
                             'type': 'object'},
 'PublicSleepTime': {'properties': {'day': {'$ref': '#/components/schemas/ISODate'},
                                    'id': {'type': 'string'},
                                    'optimal_bedtime': {'anyOf': [{'$ref': '#/components/schemas/PublicSleepTimeWindow'},
                                                                  {'type': 'null'}]},
                                    'recommendation': {'anyOf': [{'$ref': '#/components/schemas/PublicSleepTimeRecommendation'},
                                                                 {'type': 'null'}]},
                                    'status': {'anyOf': [{'$ref': '#/components/schemas/PublicSleepTimeStatus'},
                                                         {'type': 'null'}]}},
                     'required': ['id', 'day'],
                     'type': 'object'},
 'PublicSleepTimeRecommendation': {'enum': ['improve_efficiency',
                                            'earlier_bedtime',
                                            'later_bedtime',
                                            'earlier_wake_up_time',
                                            'later_wake_up_time',
                                            'follow_optimal_bedtime'],
                                   'type': 'string'},
 'PublicSleepTimeStatus': {'enum': ['not_enough_nights',
                                    'not_enough_recent_nights',
                                    'bad_sleep_quality',
                                    'only_recommended_found',
                                    'optimal_found'],
                           'type': 'string'},
 'PublicSleepTimeWindow': {'properties': {'day_tz': {'type': 'integer'},
                                          'end_offset': {'type': 'integer'},
                                          'start_offset': {'type': 'integer'}},
                           'required': ['day_tz', 'end_offset', 'start_offset'],
                           'type': 'object'},
 'PublicSleepType': {'enum': ['deleted', 'sleep', 'long_sleep', 'late_nap', 'rest'], 'type': 'string'},
 'PublicSpo2AggregatedValues': {'properties': {'average': {'type': 'number'}},
                                'required': ['average'],
                                'type': 'object'},
 'PublicVO2Max': {'properties': {'day': {'$ref': '#/components/schemas/ISODate'},
                                 'id': {'type': 'string'},
                                 'timestamp': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                 'vo2_max': {'type': 'integer'}},
                  'required': ['id', 'day', 'timestamp', 'vo2_max'],
                  'type': 'object'},
 'PublicWorkout': {'properties': {'activity': {'type': 'string'},
                                  'calories': {'anyOf': [{'type': 'number'}, {'type': 'null'}]},
                                  'day': {'$ref': '#/components/schemas/ISODate'},
                                  'distance': {'anyOf': [{'type': 'number'}, {'type': 'null'}]},
                                  'end_datetime': {'$ref': '#/components/schemas/LocalizedDateTime'},
                                  'id': {'type': 'string'},
                                  'intensity': {'$ref': '#/components/schemas/PublicWorkoutIntensity'},
                                  'label': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                                  'source': {'$ref': '#/components/schemas/PublicWorkoutSource'},
                                  'start_datetime': {'$ref': '#/components/schemas/LocalizedDateTime'}},
                   'required': ['id',
                                'activity',
                                'day',
                                'end_datetime',
                                'intensity',
                                'source',
                                'start_datetime'],
                   'type': 'object'},
 'PublicWorkoutIntensity': {'enum': ['easy', 'moderate', 'hard'], 'type': 'string'},
 'PublicWorkoutSource': {'enum': ['manual',
                                  'autodetected',
                                  'confirmed',
                                  'workout_heart_rate',
                                  'live_third_party_heart_rate',
                                  'live_oura_heart_rate'],
                         'type': 'string'},
 'ResilienceContributors': {'properties': {'daytime_recovery': {'type': 'number'},
                                           'sleep_recovery': {'type': 'number'},
                                           'stress': {'type': 'number'}},
                            'required': ['sleep_recovery', 'daytime_recovery', 'stress'],
                            'type': 'object'},
 'TagModel': {'properties': {'day': {'type': 'string'},
                             'id': {'type': 'string'},
                             'tags': {'items': {'type': 'string'}, 'type': 'array'},
                             'text': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                             'timestamp': {'$ref': '#/components/schemas/LocalDateTime'}},
              'required': ['id', 'day', 'text', 'timestamp', 'tags'],
              'type': 'object'},
 'UtcDateTime': {'type': 'string'}}


def _resolved(schema):
    return SCHEMAS[schema['$ref'].rsplit('/', 1)[-1]] if '$ref' in schema else schema


def _valid(value, schema):
    schema = _resolved(schema)
    if 'anyOf' in schema:
        return any(_valid(value, branch) for branch in schema['anyOf'])
    kind = schema.get('type')
    if kind == 'null':
        return value is None
    if kind == 'object':
        return isinstance(value, dict) and all(_valid(v, schema['properties'][k]) for k, v in value.items() if k in schema.get('properties', {}))
    if kind == 'array':
        return isinstance(value, list) and all(_valid(v, schema.get('items', {})) for v in value)
    if kind == 'integer':
        return type(value) is int
    if kind == 'number':
        return type(value) in (int, float) and math.isfinite(value)
    if kind == 'boolean':
        return type(value) is bool
    if kind == 'string':
        return isinstance(value, str)
    return True


def _presence(value, schema, prefix='', result=None):
    result = {} if result is None else result
    schema = _resolved(schema)
    if 'anyOf' in schema:
        schema = next((_resolved(x) for x in schema['anyOf'] if _resolved(x).get('type') != 'null'), {})
    if isinstance(value, dict):
        properties = schema.get('properties', {})
        for name in properties.keys() | value.keys():
            path = prefix + name
            result[path] = 'absent' if name not in value else 'explicit_null' if value[name] is None else 'present'
            if name in value:
                _presence(value[name], properties.get(name, {}), path + '.', result)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            path = prefix + str(index)
            result[path] = 'explicit_null' if item is None else 'present'
            _presence(item, schema.get('items', {}), path + '.', result)
    return result


@dataclass(frozen=True)
class OuraResource:
    """Resource-specific validated full object with private extension preservation."""
    payload: dict
    field_presence: dict
    extensions: dict

    @property
    def upstream_id(self):
        if self.resource in ('heartrate', 'ring_battery_level'):
            value = self.payload
            timestamp = instant(value['timestamp'])
            context = {k: value[k] for k in ('source', 'ring_id', 'device_id', 'device') if k in value}
            return hashlib.sha256(json.dumps([timestamp, context], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return self.payload['id']


class Absent(Enum):
    VALUE = 'absent'


ABSENT = Absent.VALUE


@dataclass(frozen=True)
class DailyResilienceModel(OuraResource):
    contributors: ResilienceContributors | Absent = ABSENT
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    level: str | Absent = ABSENT


@dataclass(frozen=True)
class EnhancedTagModel(OuraResource):
    comment: str | None | Absent = ABSENT
    custom_name: str | None | Absent = ABSENT
    end_day: str | None | Absent = ABSENT
    end_time: str | None | Absent = ABSENT
    id: str | Absent = ABSENT
    start_day: str | Absent = ABSENT
    start_time: str | Absent = ABSENT
    tag_type_code: str | None | Absent = ABSENT


@dataclass(frozen=True)
class PersonalInfoResponse(OuraResource):
    age: int | None | Absent = ABSENT
    biological_sex: str | None | Absent = ABSENT
    email: str | None | Absent = ABSENT
    height: float | None | Absent = ABSENT
    id: str | Absent = ABSENT
    weight: float | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicActivityContributors(OuraResource):
    meet_daily_targets: int | None | Absent = ABSENT
    move_every_hour: int | None | Absent = ABSENT
    recovery_time: int | None | Absent = ABSENT
    stay_active: int | None | Absent = ABSENT
    training_frequency: int | None | Absent = ABSENT
    training_volume: int | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicDailyActivity(OuraResource):
    active_calories: int | Absent = ABSENT
    average_met_minutes: float | Absent = ABSENT
    class_5_min: str | None | Absent = ABSENT
    contributors: PublicActivityContributors | Absent = ABSENT
    day: str | Absent = ABSENT
    equivalent_walking_distance: int | Absent = ABSENT
    high_activity_met_minutes: int | Absent = ABSENT
    high_activity_time: int | Absent = ABSENT
    id: str | Absent = ABSENT
    inactivity_alerts: int | Absent = ABSENT
    low_activity_met_minutes: int | Absent = ABSENT
    low_activity_time: int | Absent = ABSENT
    medium_activity_met_minutes: int | Absent = ABSENT
    medium_activity_time: int | Absent = ABSENT
    met: PublicSample | Absent = ABSENT
    meters_to_target: int | Absent = ABSENT
    non_wear_time: int | Absent = ABSENT
    resting_time: int | Absent = ABSENT
    score: int | None | Absent = ABSENT
    sedentary_met_minutes: int | Absent = ABSENT
    sedentary_time: int | Absent = ABSENT
    steps: int | Absent = ABSENT
    target_calories: int | Absent = ABSENT
    target_meters: int | Absent = ABSENT
    timestamp: str | Absent = ABSENT
    total_calories: int | Absent = ABSENT


@dataclass(frozen=True)
class PublicDailyCardiovascularAge(OuraResource):
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    pulse_wave_velocity: float | None | Absent = ABSENT
    vascular_age: int | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicDailyReadiness(OuraResource):
    contributors: PublicReadinessContributors | Absent = ABSENT
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    score: int | None | Absent = ABSENT
    temperature_deviation: float | None | Absent = ABSENT
    temperature_trend_deviation: float | None | Absent = ABSENT
    timestamp: str | Absent = ABSENT


@dataclass(frozen=True)
class PublicDailySleep(OuraResource):
    contributors: PublicSleepContributors | Absent = ABSENT
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    score: int | None | Absent = ABSENT
    timestamp: str | Absent = ABSENT


@dataclass(frozen=True)
class PublicDailySpO2(OuraResource):
    breathing_disturbance_index: int | None | Absent = ABSENT
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    spo2_percentage: PublicSpo2AggregatedValues | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicDailyStress(OuraResource):
    day: str | Absent = ABSENT
    day_summary: str | None | Absent = ABSENT
    id: str | Absent = ABSENT
    recovery_high: int | None | Absent = ABSENT
    stress_high: int | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicHeartRateRow(OuraResource):
    bpm: int | Absent = ABSENT
    source: str | Absent = ABSENT
    timestamp: str | Absent = ABSENT
    timestamp_unix: int | Absent = ABSENT


@dataclass(frozen=True)
class PublicModifiedSleepModel(OuraResource):
    app_sleep_phase_5_min: str | None | Absent = ABSENT
    average_breath: float | None | Absent = ABSENT
    average_heart_rate: float | None | Absent = ABSENT
    average_hrv: int | None | Absent = ABSENT
    awake_time: int | None | Absent = ABSENT
    bedtime_end: str | Absent = ABSENT
    bedtime_start: str | Absent = ABSENT
    day: str | Absent = ABSENT
    deep_sleep_duration: int | None | Absent = ABSENT
    efficiency: int | None | Absent = ABSENT
    heart_rate: PublicSample | None | Absent = ABSENT
    hrv: PublicSample | None | Absent = ABSENT
    id: str | Absent = ABSENT
    latency: int | None | Absent = ABSENT
    light_sleep_duration: int | None | Absent = ABSENT
    low_battery_alert: bool | Absent = ABSENT
    lowest_heart_rate: int | None | Absent = ABSENT
    movement_30_sec: str | None | Absent = ABSENT
    period: int | Absent = ABSENT
    readiness: PublicReadiness | None | Absent = ABSENT
    readiness_score_delta: int | None | Absent = ABSENT
    rem_sleep_duration: int | None | Absent = ABSENT
    restless_periods: int | None | Absent = ABSENT
    ring_id: str | None | Absent = ABSENT
    sleep_algorithm_version: str | None | Absent = ABSENT
    sleep_analysis_reason: str | None | Absent = ABSENT
    sleep_phase_30_sec: str | None | Absent = ABSENT
    sleep_phase_5_min: str | None | Absent = ABSENT
    sleep_score_delta: int | None | Absent = ABSENT
    time_in_bed: int | Absent = ABSENT
    total_sleep_duration: int | None | Absent = ABSENT
    type: str | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicReadiness(OuraResource):
    contributors: PublicReadinessContributors | Absent = ABSENT
    score: int | None | Absent = ABSENT
    temperature_deviation: float | None | Absent = ABSENT
    temperature_trend_deviation: float | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicReadinessContributors(OuraResource):
    activity_balance: int | None | Absent = ABSENT
    body_temperature: int | None | Absent = ABSENT
    hrv_balance: int | None | Absent = ABSENT
    previous_day_activity: int | None | Absent = ABSENT
    previous_night: int | None | Absent = ABSENT
    recovery_index: int | None | Absent = ABSENT
    resting_heart_rate: int | None | Absent = ABSENT
    sleep_balance: int | None | Absent = ABSENT
    sleep_regularity: int | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicRestModeEpisode(OuraResource):
    tags: list[str] | Absent = ABSENT
    timestamp: str | Absent = ABSENT


@dataclass(frozen=True)
class PublicRestModePeriod(OuraResource):
    end_day: str | None | Absent = ABSENT
    end_time: str | None | Absent = ABSENT
    episodes: list[PublicRestModeEpisode] | Absent = ABSENT
    id: str | Absent = ABSENT
    start_day: str | Absent = ABSENT
    start_time: str | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicRingBatteryLevelRow(OuraResource):
    charging: bool | None | Absent = ABSENT
    in_charger: bool | None | Absent = ABSENT
    level: int | Absent = ABSENT
    timestamp: str | Absent = ABSENT
    timestamp_unix: int | Absent = ABSENT


@dataclass(frozen=True)
class PublicRingConfiguration(OuraResource):
    color: str | None | Absent = ABSENT
    design: str | None | Absent = ABSENT
    firmware_version: str | None | Absent = ABSENT
    hardware_type: str | None | Absent = ABSENT
    id: str | Absent = ABSENT
    set_up_at: str | None | Absent = ABSENT
    size: int | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicSample(OuraResource):
    interval: float | Absent = ABSENT
    items: list[float | None] | Absent = ABSENT
    timestamp: str | Absent = ABSENT


@dataclass(frozen=True)
class PublicSession(OuraResource):
    day: str | Absent = ABSENT
    end_datetime: str | Absent = ABSENT
    heart_rate: PublicSample | None | Absent = ABSENT
    heart_rate_variability: PublicSample | None | Absent = ABSENT
    id: str | Absent = ABSENT
    mood: str | None | Absent = ABSENT
    motion_count: PublicSample | None | Absent = ABSENT
    start_datetime: str | Absent = ABSENT
    type: str | Absent = ABSENT


@dataclass(frozen=True)
class PublicSleepContributors(OuraResource):
    deep_sleep: int | None | Absent = ABSENT
    efficiency: int | None | Absent = ABSENT
    latency: int | None | Absent = ABSENT
    rem_sleep: int | None | Absent = ABSENT
    restfulness: int | None | Absent = ABSENT
    timing: int | None | Absent = ABSENT
    total_sleep: int | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicSleepTime(OuraResource):
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    optimal_bedtime: PublicSleepTimeWindow | None | Absent = ABSENT
    recommendation: str | None | Absent = ABSENT
    status: str | None | Absent = ABSENT


@dataclass(frozen=True)
class PublicSleepTimeWindow(OuraResource):
    day_tz: int | Absent = ABSENT
    end_offset: int | Absent = ABSENT
    start_offset: int | Absent = ABSENT


@dataclass(frozen=True)
class PublicSpo2AggregatedValues(OuraResource):
    average: float | Absent = ABSENT


@dataclass(frozen=True)
class PublicVO2Max(OuraResource):
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    timestamp: str | Absent = ABSENT
    vo2_max: int | Absent = ABSENT


@dataclass(frozen=True)
class PublicWorkout(OuraResource):
    activity: str | Absent = ABSENT
    calories: float | None | Absent = ABSENT
    day: str | Absent = ABSENT
    distance: float | None | Absent = ABSENT
    end_datetime: str | Absent = ABSENT
    id: str | Absent = ABSENT
    intensity: str | Absent = ABSENT
    label: str | None | Absent = ABSENT
    source: str | Absent = ABSENT
    start_datetime: str | Absent = ABSENT


@dataclass(frozen=True)
class ResilienceContributors(OuraResource):
    daytime_recovery: float | Absent = ABSENT
    sleep_recovery: float | Absent = ABSENT
    stress: float | Absent = ABSENT


@dataclass(frozen=True)
class TagModel(OuraResource):
    day: str | Absent = ABSENT
    id: str | Absent = ABSENT
    tags: list[str] | Absent = ABSENT
    text: str | None | Absent = ABSENT
    timestamp: str | Absent = ABSENT


RESOURCE_MODELS = {
    'daily_activity': PublicDailyActivity,
    'daily_cardiovascular_age': PublicDailyCardiovascularAge,
    'daily_readiness': PublicDailyReadiness,
    'daily_resilience': DailyResilienceModel,
    'daily_sleep': PublicDailySleep,
    'daily_spo2': PublicDailySpO2,
    'daily_stress': PublicDailyStress,
    'enhanced_tag': EnhancedTagModel,
    'heartrate': PublicHeartRateRow,
    'personal_info': PersonalInfoResponse,
    'rest_mode_period': PublicRestModePeriod,
    'ring_battery_level': PublicRingBatteryLevelRow,
    'ring_configuration': PublicRingConfiguration,
    'session': PublicSession,
    'sleep': PublicModifiedSleepModel,
    'sleep_time': PublicSleepTime,
    'tag': TagModel,
    'vO2_max': PublicVO2Max,
    'workout': PublicWorkout,
}
for _resource, _model in RESOURCE_MODELS.items():
    _model.resource = _resource
    _model.schema = SCHEMAS[RESOURCE_SCHEMAS[_resource]]

def _typed(value, schema):
    if '$ref' in schema:
        name = schema['$ref'].rsplit('/', 1)[-1]
        resolved = SCHEMAS[name]
        if resolved.get('type') == 'object' and isinstance(value, dict):
            return _construct(globals()[name], value, resolved)
        return _typed(value, resolved)
    if 'anyOf' in schema:
        branch = next((x for x in schema['anyOf'] if _valid(value, x)), {})
        return _typed(value, branch)
    if isinstance(value, list):
        return [_typed(x, schema.get('items', {})) for x in value]
    return deepcopy(value)


def _construct(model, value, schema):
    properties = schema.get('properties', {})
    return model(payload=deepcopy(value), field_presence=_presence(value, schema),
                 extensions={k: deepcopy(v) for k,v in value.items() if k not in properties},
                 **{k: _typed(v, properties[k]) for k,v in value.items() if k in properties})


def decode_resource(resource, payload):
    model = RESOURCE_MODELS.get(resource)
    if model is None or not isinstance(payload, dict) or not _valid(payload, model.schema):
        raise HealthError('CHANNEL_INVALID', 'Oura resource has an unusable record shape')
    identity = 'timestamp' if resource in ('heartrate', 'ring_battery_level') else 'id'
    if not isinstance(payload.get(identity), str) or not payload[identity]:
        raise HealthError('CHANNEL_INVALID', 'Oura resource is missing its required identity')
    if resource == 'heartrate' and not isinstance(payload.get('source'), str):
        raise HealthError('CHANNEL_INVALID', 'Oura sample is missing its source context')
    value = deepcopy(payload)
    result = _construct(model, value, model.schema)
    result.upstream_id  # Validate timestamp identities before any channel mutation.
    return result
