# Oura unified mapping inventory

Oura integrator `2` targets preserved OpenAPI snapshot `1.43` (API `2.0`). This inventory classifies every snapshot leaf for all 19 resources. Channel persistence retains the complete source object before mapping, including unknown additive fields. The integrator reads immutable committed channel revisions; original snapshots remain unchanged.

A mapped classification describes supported source encodings. `mapping_coverage()` additionally reports unknown field paths and fields whose values cannot be decoded. Undecodable strings or sample encodings remain channel-only and do not fabricate measurements. Explicit source deletion (`sleep.type=deleted`) withdraws all mapped children; an empty collection is never deletion evidence.

HeartRate points preserve the direct source scene (including rest) or use the original sleep/session array index as the child identity. Nulls consume time and decoding budget without creating points. Zero is valid. Invalid heart rate values or timing fail integration and leave committed revisions pending.

One closed HeartRate window per sleep carries available mean_bpm and minimum_bpm with independent field states. Only long_sleep with a minimum yields a resting HeartRateEstimate. Its assessment_of points to the episode and derived_from to the summary. Readiness contributors remain native scores.

SignalSeries payloads contain at most 256 typed SignalSample values. Chunks have stable source child keys and parent SourceReference links. Numeric sample nulls stay explicit nulls. Movement and activity classifications retain source methods; sleep-stage streams retain distinct 30-second and 5-minute methods, and neither is added to episode durations. The transitional app sleep-stage string remains channel-only. HRV method is `oura_unknown`; SDNN and RMSSD remain separate. Native resilience contributors retain an Oura-specific unit because the snapshot does not document a common score scale.

Daily records expose source reporting dates, with source timestamps and offsets in encrypted lineage. Unoffset enhanced-tag times remain typed local strings and do not become invented instants. Source IDs and all immutable revision/archive/hash references stay in lineage. Public payloads contain typed health/device data rather than raw platform JSON. Personal email remains channel-only.

The current channel integrator supports at most 4,096 projections and 32,768 decoded numeric/classification/stage positions per source record. A preflight additionally bounds source traversal to 65,536 container entries, 16,384 field-name characters and 32 nesting levels. It counts dense stage runs without building interval lists, and checks these budgets before public projection/sample construction. Oversized records raise safe `MAPPING_BUDGET`; their full channel revision and raw evidence remain durable, integration stays pending and no partial projection set is committed. This is an explicit supported-record limit, not truncated collection. Coverage classification is computed once per revision, and mapping stays synchronous on the collector/integration thread.

## daily_activity

Source schema: `PublicDailyActivity`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `active_calories` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `average_met_minutes` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `class_5_min` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `equivalent_walking_distance` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `high_activity_met_minutes` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `high_activity_time` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `inactivity_alerts` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `low_activity_met_minutes` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `low_activity_time` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `medium_activity_met_minutes` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `medium_activity_time` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `meters_to_target` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `non_wear_time` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `resting_time` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `score` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `sedentary_met_minutes` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `sedentary_time` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `steps` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `target_calories` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `target_meters` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `total_calories` | mapped | DailyActivity named field, native activity Score or unit-bearing NamedQuantity; targets and durations retain source meaning. |
| `contributors.meet_daily_targets` | mapped | DailyActivity.contributors native Oura activity contributor Score; never physiological measurements. |
| `contributors.move_every_hour` | mapped | DailyActivity.contributors native Oura activity contributor Score; never physiological measurements. |
| `contributors.recovery_time` | mapped | DailyActivity.contributors native Oura activity contributor Score; never physiological measurements. |
| `contributors.stay_active` | mapped | DailyActivity.contributors native Oura activity contributor Score; never physiological measurements. |
| `contributors.training_frequency` | mapped | DailyActivity.contributors native Oura activity contributor Score; never physiological measurements. |
| `contributors.training_volume` | mapped | DailyActivity.contributors native Oura activity contributor Score; never physiological measurements. |
| `met.interval` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `met.items[]` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `met.timestamp` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |

## daily_sleep

Source schema: `PublicDailySleep`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `score` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `contributors.deep_sleep` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.efficiency` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.latency` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.rem_sleep` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.restfulness` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.timing` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.total_sleep` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |

## daily_readiness

Source schema: `PublicDailyReadiness`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `score` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `temperature_deviation` | mapped | Signed Celsius temperature-deviation Observation; distinct from absolute temperature. |
| `temperature_trend_deviation` | mapped | Signed Celsius temperature-deviation Observation; distinct from absolute temperature. |
| `contributors.activity_balance` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.body_temperature` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.hrv_balance` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.previous_day_activity` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.previous_night` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.recovery_index` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.resting_heart_rate` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.sleep_balance` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `contributors.sleep_regularity` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |

## sleep

Source schema: `PublicModifiedSleepModel`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `average_breath` | mapped | Sleep-related Observation with mean/minimum aggregation; HRV method explicitly oura_unknown. |
| `average_heart_rate` | mapped | HeartRate sleep window summary. The long_sleep minimum also supplies a resting HeartRateEstimate. |
| `average_hrv` | mapped | Sleep-related Observation with mean/minimum aggregation; HRV method explicitly oura_unknown. |
| `awake_time` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `bedtime_end` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `bedtime_start` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `deep_sleep_duration` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `efficiency` | mapped | SleepAssessment efficiency ratio or signed native score delta linked to SleepEpisode. |
| `latency` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `light_sleep_duration` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `low_battery_alert` | channel_only | Sleep-specific device alert without a dated battery measurement. |
| `lowest_heart_rate` | mapped | HeartRate sleep window summary. The long_sleep minimum also supplies a resting HeartRateEstimate. |
| `movement_30_sec` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `period` | channel_only | ECore internal period identifier; source identity remains on revision lineage. |
| `readiness_score_delta` | mapped | SleepAssessment efficiency ratio or signed native score delta linked to SleepEpisode. |
| `rem_sleep_duration` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `restless_periods` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `sleep_algorithm_version` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `sleep_analysis_reason` | channel_only | Source processing/update reason, not a physiological quantity. |
| `sleep_phase_30_sec` | mapped | SleepStageInterval with source method, source code, duration and actual interval; unknown codes remain channel-only. |
| `sleep_phase_5_min` | mapped | SleepStageInterval with source method, source code, duration and actual interval; unknown codes remain channel-only. |
| `sleep_score_delta` | mapped | SleepAssessment efficiency ratio or signed native score delta linked to SleepEpisode. |
| `time_in_bed` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `total_sleep_duration` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `type` | mapped | SleepEpisode duration, kind or algorithm field; stage totals are never summed with in-bed duration. |
| `ring_id` | channel_only | Deprecated nullable opaque ring identifier; no reliable device relationship. |
| `app_sleep_phase_5_min` | channel_only | Transitional app-aligned duplicate encoding; primary stage streams retain their own methods. |
| `heart_rate.interval` | mapped | HeartRate points at timestamp plus original index times interval, linked to the parent event. |
| `heart_rate.items[]` | mapped | HeartRate points at timestamp plus original index times interval, linked to the parent event. |
| `heart_rate.timestamp` | mapped | HeartRate points at timestamp plus original index times interval, linked to the parent event. |
| `hrv.interval` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `hrv.items[]` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `hrv.timestamp` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `readiness.score` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.temperature_deviation` | mapped | Signed Celsius temperature-deviation Observation; distinct from absolute temperature. |
| `readiness.temperature_trend_deviation` | mapped | Signed Celsius temperature-deviation Observation; distinct from absolute temperature. |
| `readiness.contributors.activity_balance` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.body_temperature` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.hrv_balance` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.previous_day_activity` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.previous_night` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.recovery_index` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.resting_heart_rate` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.sleep_balance` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |
| `readiness.contributors.sleep_regularity` | mapped | SleepAssessment or RecoveryAssessment native Oura Score/contributor Score; null and missing remain distinct. |

## heartrate

Source schema: `PublicHeartRateRow`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `timestamp_unix` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `bpm` | mapped | HeartRate point at timestamp with source context in lineage. |
| `source` | mapped | HeartRate point at timestamp with source context in lineage. |

## daily_spo2

Source schema: `PublicDailySpO2`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `breathing_disturbance_index` | mapped | Observation with canonical metric/unit, aggregation and context; SpO2 percent divides by 100 with formula lineage. |
| `spo2_percentage.average` | mapped | Observation with canonical metric/unit, aggregation and context; SpO2 percent divides by 100 with formula lineage. |

## daily_cardiovascular_age

Source schema: `PublicDailyCardiovascularAge`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `pulse_wave_velocity` | mapped | Observation with canonical metric/unit, aggregation and context; SpO2 percent divides by 100 with formula lineage. |
| `vascular_age` | mapped | Observation with canonical metric/unit, aggregation and context; SpO2 percent divides by 100 with formula lineage. |

## vO2_max

Source schema: `PublicVO2Max`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `vo2_max` | mapped | Observation with canonical metric/unit, aggregation and context; SpO2 percent divides by 100 with formula lineage. |

## workout

Source schema: `PublicWorkout`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `activity` | mapped | WorkoutSession named field; kcal/distance also project linked interval-sum Observations. |
| `calories` | mapped | WorkoutSession named field; kcal/distance also project linked interval-sum Observations. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `distance` | mapped | WorkoutSession named field; kcal/distance also project linked interval-sum Observations. |
| `end_datetime` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `intensity` | mapped | WorkoutSession named field; kcal/distance also project linked interval-sum Observations. |
| `label` | mapped | WorkoutSession named field; kcal/distance also project linked interval-sum Observations. |
| `source` | mapped | WorkoutSession named field; kcal/distance also project linked interval-sum Observations. |
| `start_datetime` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |

## daily_stress

Source schema: `PublicDailyStress`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `day_summary` | mapped | WellbeingAssessment category or stress/recovery duration NamedQuantity in seconds. |
| `recovery_high` | mapped | WellbeingAssessment category or stress/recovery duration NamedQuantity in seconds. |
| `stress_high` | mapped | WellbeingAssessment category or stress/recovery duration NamedQuantity in seconds. |

## daily_resilience

Source schema: `DailyResilienceModel`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `level` | mapped | WellbeingAssessment category or NamedQuantity with oura_resilience_native unit; no undocumented numeric score scale. |
| `contributors.sleep_recovery` | mapped | WellbeingAssessment category or NamedQuantity with oura_resilience_native unit; no undocumented numeric score scale. |
| `contributors.daytime_recovery` | mapped | WellbeingAssessment category or NamedQuantity with oura_resilience_native unit; no undocumented numeric score scale. |
| `contributors.stress` | mapped | WellbeingAssessment category or NamedQuantity with oura_resilience_native unit; no undocumented numeric score scale. |

## session

Source schema: `PublicSession`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `end_datetime` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `mood` | mapped | MindfulnessSession kind or source mood; related signals remain independent bounded entities. |
| `start_datetime` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `type` | mapped | MindfulnessSession kind or source mood; related signals remain independent bounded entities. |
| `heart_rate.interval` | mapped | HeartRate points at timestamp plus original index times interval, linked to the parent event. |
| `heart_rate.items[]` | mapped | HeartRate points at timestamp plus original index times interval, linked to the parent event. |
| `heart_rate.timestamp` | mapped | HeartRate points at timestamp plus original index times interval, linked to the parent event. |
| `heart_rate_variability.interval` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `heart_rate_variability.items[]` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `heart_rate_variability.timestamp` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `motion_count.interval` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `motion_count.items[]` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |
| `motion_count.timestamp` | mapped | SignalSeries and SignalSample in separate chunks of at most 256 samples, with source-child parent reference. |

## tag

Source schema: `TagModel`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `text` | mapped | Annotation source labels/codes/text/comment/custom name or local source times preserved verbatim. |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `tags[]` | mapped | Annotation source labels/codes/text/comment/custom name or local source times preserved verbatim. |

## enhanced_tag

Source schema: `EnhancedTagModel`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `tag_type_code` | mapped | Annotation source labels/codes/text/comment/custom name or local source times preserved verbatim. |
| `start_time` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `end_time` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `start_day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `end_day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `comment` | mapped | Annotation source labels/codes/text/comment/custom name or local source times preserved verbatim. |
| `custom_name` | mapped | Annotation source labels/codes/text/comment/custom name or local source times preserved verbatim. |

## rest_mode_period

Source schema: `PublicRestModePeriod`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `end_day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `end_time` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `episodes[].tags[]` | mapped | RestPeriod source date bounds and typed RestEpisode timestamps/tag labels. |
| `episodes[].timestamp` | mapped | RestPeriod source date bounds and typed RestEpisode timestamps/tag labels. |
| `start_day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `start_time` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |

## sleep_time

Source schema: `PublicSleepTime`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `day` | mapped | Source reporting date and optional typed period/end-date fields; never fabricated UTC instants. |
| `optimal_bedtime.day_tz` | mapped | SleepRecommendation status/action and date-relative optimal window with original signed second offsets. |
| `optimal_bedtime.end_offset` | mapped | SleepRecommendation status/action and date-relative optimal window with original signed second offsets. |
| `optimal_bedtime.start_offset` | mapped | SleepRecommendation status/action and date-relative optimal window with original signed second offsets. |
| `recommendation` | mapped | SleepRecommendation status/action and date-relative optimal window with original signed second offsets. |
| `status` | mapped | SleepRecommendation status/action and date-relative optimal window with original signed second offsets. |

## personal_info

Source schema: `PersonalInfoResponse`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `age` | mapped | HealthProfile reported age, biological sex, height in meters or weight in kilograms; never infer birth date. |
| `weight` | mapped | HealthProfile reported age, biological sex, height in meters or weight in kilograms; never infer birth date. |
| `height` | mapped | HealthProfile reported age, biological sex, height in meters or weight in kilograms; never infer birth date. |
| `biological_sex` | mapped | HealthProfile reported age, biological sex, height in meters or weight in kilograms; never infer birth date. |
| `email` | channel_only | Private account contact information, not unified health data. |

## ring_configuration

Source schema: `PublicRingConfiguration`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `id` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `color` | mapped | DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology. |
| `design` | mapped | DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology. |
| `firmware_version` | mapped | DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology. |
| `hardware_type` | mapped | DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology. |
| `set_up_at` | mapped | DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology. |
| `size` | mapped | DeviceSnapshot device configuration, setup time and hardware/software fields; separate from physiology. |

## ring_battery_level

Source schema: `PublicRingBatteryLevelRow`.

| Source field path | Classification | Unified destination / reason |
| --- | --- | --- |
| `timestamp` | mapped | Source time/offset lineage and actual event interval when an offset is supplied; daily dates remain dates. |
| `timestamp_unix` | metadata | Immutable source identity or redundant source time retained in channel evidence and lineage. |
| `charging` | mapped | DeviceObservation battery ratio (percent / 100), charging or charger state. |
| `in_charger` | mapped | DeviceObservation battery ratio (percent / 100), charging or charger state. |
| `level` | mapped | DeviceObservation battery ratio (percent / 100), charging or charger state. |
