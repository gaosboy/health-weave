# Oura synchronization, channel models, and unified health data

The channel integration rules in this historical document were superseded by the [channel integrator design](2026-12-11-channel-integrators-design.md).

Authorization amendment, 2026-12-09: the user superseded the original resource-selected consent design. Current binding omits scope entirely and has no --items selector; users choose on Oura’s page. Sync --items remains a data filter. See [current authorization behavior](../../oura-api/binding.md).

Status: revised design approved for implementation by the user, 2026-12-09. Incorporates the user's three design corrections: independent persistent channel models before unified mapping, a unified model informed by Oura/WHOOP/Apple Health, and strictly serial automatic pagination. This document describes planned behavior, not implemented capabilities. The original revision was design-only; implementation is tracked in the [execution plan](../plans/2026-12-09-oura-sync.md). Consumer SKILL updates remain outside this round.

## 1. Objective, evidence, and decisions

Implement complete Oura collection over selectable resources and explicit windows, with full and incremental modes composed from the same range operation. Each page must first enter the persistent Oura data model, then be mapped into unified candidates and merged into the unified health model. Provide an installed CLI after implementation and synthetic end-to-end tests.

The system has **two model families**:

1. A unified health model, defined by Language and shared by consumers, combining semantically compatible data from multiple channels.
2. A channel data model for each source, preserving that platform's complete data structure and independent revisions. This round implements Oura's model. WHOOP and Apple Health models will be implemented with their future adapters.

Encrypted raw archives remain acquisition evidence, not a third business model and not a substitute for the channel model. A record that cannot yet map to a unified entity must still be collected and persisted in the channel model.

Decisions superseding the first proposal:

- Do not preserve the current two-metric Observation implementation, old health interfaces, injected demo adapters, group-key scheme, or legacy health archive/schema compatibility as design constraints. Observation may remain a useful *new* scalar concept within the broader model; it is not the foundation to which everything must conform.
- Do not require a migration of legacy synthetic Observation data. Do preserve existing Accounts, caller/owner semantics, Oura bindings and credentials. Never reset a runtime or discard data automatically. Unsupported old health state must fail explicitly and require a separately authorized cleanup/import decision; it must not block choosing the new model.
- Replace the previous archive-to-candidate shortcut with archive → persisted channel revision → mapping → Merge → unified commit.
- Pagination is serial at both levels: resource → time slice → API cursor page. No parallel page requests, resource fan-out, prefetch, or unbounded collection in memory.

The current implementation remains binding-only for Oura; this proposal does not change that fact. The repository's earlier target documents describe one persistent health model without a channel health store. This proposal explicitly supersedes those target provisions for the synchronization work; update the architecture/health-model documents and paired engineering guides together when this proposal is approved for implementation. Do not rewrite runtime capability claims before the code exists.

References reviewed:

- [Architecture contracts](../../agent-guides/architecture.md), [source integration](../../agent-guides/source-integration.md), [runtime security](../../agent-guides/runtime-data.md), [applications](../../agent-guides/applications.md), [verification](../../agent-guides/verification.md), [target health model](../../design/health-model.md), and [current runtime](../../design/runtime.md).
- OuraApp `core/core/record/sync.py`, `core/core/record/model.py`, and `core/link/oura_v2/api.py`: independent channel records, resource selection, time slicing plus cursor pagination, per-resource progress, and seven-day overlap inform this design. Do not copy its accumulation of every page into one in-memory list.
- [Oura v2 documentation](https://cloud.ouraring.com/v2/docs), [official OpenAPI 1.43](https://cloud.ouraring.com/v2/static/json/openapi-1.43.json), [authentication](https://cloud.ouraring.com/docs/authentication), and [modern discovery](https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous/.well-known/openid-configuration). On 2026-12-09 the public OpenAPI bytes matched the repository SHA-256 `235e5f2f762756fc37ea24a894d184a4cdb92743c7d2b909b13ace924bd8a73d`; API version is 2.0. Keep original snapshots unchanged.
- [WHOOP snapshot notes](../../whoop-api/README.md) and official [Sleep](https://developer.whoop.com/docs/developing/user-data/sleep/), [Recovery](https://developer.whoop.com/docs/developing/user-data/recovery/), [Cycle](https://developer.whoop.com/docs/developing/user-data/cycle/), and [Workout](https://developer.whoop.com/docs/developing/user-data/workout/) models. These distinguish physiological cycles, event relationships, score states, and source timestamps/units.
- Apple Health design uses HealthKit's documented structures as the reference, not an assumed cloud REST API: [data types](https://developer.apple.com/documentation/healthkit/data-types.md), [sample producer information](https://developer.apple.com/documentation/healthkit/hksourcerevision.md), [sleep categories](https://developer.apple.com/documentation/healthkit/hkcategoryvaluesleepanalysis.md), [HRV SDNN](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/heartratevariabilitysdnn.md), and [anchored additions/deletions](https://developer.apple.com/documentation/healthkit/hkanchoredobjectquery.md), read on 2026-12-09. An Apple connector's future transport (device bridge or export import) requires its own design.

## 2. Scope and architectural boundaries

Collect all 19 ordinary Oura usercollection resources in snapshot 1.43, subject to actual consent and platform availability. Complete collection means every returned record and field, including nested series, contributor scores, personal metadata and device configuration, reaches the channel model with original values and field presence. It does not promise unavailable/unconsented data, deleted history the API cannot return, or HealthKit/WHOOP collection this round.

| Component | Responsibility |
| --- | --- |
| Language | Unified health/device entities, units, field states, channel revision references, synchronization contracts and validation |
| Oura Link | Private Oura models/store, credentials, refresh, HTTP, exact-byte archives, serial collection, channel persistence and channel-to-unified mapping |
| Engine | Plans/scopes runs, invokes Link stages, prepares cross-source candidates, invokes Merge, commits unified data and reconciles progress/recovery |
| Merge | Matches and selects compatible unified candidates; returns proposals; never reads channel databases or platform credentials |
| ToolChain | Public synchronization, query, explanation and recovery operations |
| Applications | CLI, analysis and reports through ToolChain; no direct channel SQL, adapter calls or platform-shaped report logic |

Oura typed models belong under `core/adapters/link/oura/`; channel stores live under `data/providers/oura/` outside source. Later WHOOP and Apple Health adapters own their own equivalent models/stores. Channel-specific payloads do not become a second public application health API. A future channel diagnostic/export must use an explicit scoped ToolChain operation rather than leaking private storage into applications.

A versioned Link contract exposes distinct collection/persistence and mapping stages. Engine receives immutable channel revision references, not Oura health payloads for direct parsing. No optional compatibility path for old `fetch()/normalize()` behavior is required; adapters, assembly validation and tests can move to the new contract together. Link and Merge remain independently assembled trusted Python components.

The following remain outside this round: WHOOP/Apple connectors, webhooks, scheduling, manual event merge/split, full fuzzy cross-source event matching, new reports for every entity, and SKILL work. Model relationships, source identity and provenance must support those future integrations without importing their SDKs or creating placeholder adapters now.

## 3. Required processing chain

```mermaid
flowchart TD
    CLI[CLI / script] --> OPS[ToolChain sync]
    OPS --> ENGINE[Engine run planner]
    ENGINE --> FETCH[Link: fetch one page]
    FETCH --> ARCHIVE[Persist encrypted exact raw evidence]
    ARCHIVE --> CHANNEL[Transaction: Oura records and revisions<br/>page receipt and mapping outbox]
    CHANNEL --> MAP[Link: read committed revisions and map]
    MAP --> MERGE[Merge unified candidates]
    MERGE --> UNIFIED[Transaction: unified records and lineage<br/>projected source heads and integration receipt]
    UNIFIED --> ACK[Acknowledge outbox and release page memory]
    ACK --> MORE{More pages or slices?}
    MORE -->|Yes, serially| FETCH
    MORE -->|No| RESULT[Resource and run results]
```

Mapping must read **committed** channel revisions. It cannot consume a network-only DTO while separately promising to save it later. Collection success is durable independently of integration success. If mapping/Merge/commit fails, retain the channel data and pending work, mark integration failed/pending, and continue subsequent serial collection within configured budgets. Release each page before the next request. The outbox resides on disk, so an integration backlog does not become an in-memory queue.

The encrypted archive envelope retains resource and schema identity, owner/connection, operation/slice/page identity, logical and transport windows, acquisition sequence, fetched time and exact raw-byte hash, so orphan evidence can reconstruct channel work. Request context excludes authentication headers, tokens, cookies and secrets. Pagination completion is verified from the archived response and persisted page receipts, never guessed from missing files.

No distributed transaction across the channel store and core store is assumed. Correctness comes from channel transactions, durable revision references/outbox, idempotent core receipts, and reconciliation, described in section 9.

## 4. Persistent Oura channel model

### 4.1 Record envelope and typed resource payloads

Each source object has a `ChannelRecordKey(source, account_id, connection_id, resource, upstream_id)`. A revision contains:

```text
ChannelRevision
  key, channel_revision, channel_schema_version
  acquisition_sequence, upstream_updated_at?, revision_basis
  payload: typed platform resource model
  field_presence: present | explicit_null | absent (including nested paths)
  payload_fingerprint, lifecycle: active | deleted
  archive_id, raw_payload_hash, raw_json_pointer
  first_seen_at, fetched_at
  original_event_times?, original_reporting_date?, original_offsets?
  origin: platform object / producer / device / imported-source identifiers
```

Use one typed Oura payload per resource with original field names, values, units, nested structures, IDs and source relationships. Validate shape separately from unified semantic interpretation. For example, persist a newly observed sleep-stage encoding even when its unified decoder is not available. Preserve unknown additive fields in the channel payload's explicitly private extension area and raw archive; classify/report their unified mapping coverage. This extension area is allowed in the channel model, not as an untyped escape hatch in public unified entities.

Store the full resource response rather than requesting reduced `fields`. Do not remove email, ring IDs, firmware, contributor scores or other non-health fields from the channel copy; unified mapping can deliberately exclude them. Preserve unknown enum values instead of dropping the entire record. Invalid required record identity or structurally unusable records retain raw evidence and fail the page's channel commit rather than silently counting as complete.

For id-less samples, use a resource-specific natural key: heart-rate timestamp plus source context, and battery timestamp plus device context when provided. Exact duplicate objects are idempotent. Different objects with the same key in one acquisition cause a conflict, never an arbitrary last-row-wins replacement. WHOOP/Apple source IDs are future opaque keys, not assumed to share Oura's ID format.

### 4.2 Store, versions and durable change feed

Use an independent Oura health SQLite store, separate from `auth.sqlite3`. Logical tables include resource current heads, immutable changed record revisions, acquisition/page receipts, resource coverage and a mapping outbox. Separate typed payload/schema decoders by resource; common envelope storage is acceptable and does not mean one generic unvalidated JSON model.

Encrypt channel health payloads using the connection's system-keyring-backed key; use private file permissions. Minimal owner/connection/resource/time indexing and job metadata may remain plaintext, as in the core store, and that exposure must be documented. Raw archives remain encrypted. Never use demo file keys for Oura.

A changed payload or explicit tombstone creates a channel revision; identical content only records another acquisition observation/evidence reference. Allocate a durable monotonic acquisition sequence before issuing each page request; do not mistake it for an upstream revision. Oura collections do not generally expose a monotonic source version. Late replay of an older acquisition cannot overwrite a newer channel head. A new request can still receive stale data from Oura; acquisition ordering cannot detect that upstream behavior.

Keep the immutable channel revisions needed by pending mapping, committed lineage, and retained historical projection receipts. Do not delete them while referenced. Retention/compaction must become an explicit later operation; it cannot be an incidental overwrite during sync. Mapping upgrades can read stored channel state without fetching Oura again; archival replay remains available to rebuild the channel model itself.

Every successful page transaction atomically persists its records/revisions, evidence links, receipt and outbox entries. Unchanged objects already integrated under the active mapper do not generate unnecessary mapping work. A new mapper version explicitly schedules relevant channel heads for remapping.

## 5. Unified health model for three platforms

### 5.1 Public envelope and semantics

Define new entities without preserving the current Observation schema. Every unified record has Owner, stable ID, entity type/schema version, revision/lifecycle, actual optional event interval, optional source reporting date/timezone/offset, processing state, validated payload, per-field states and lineage. Reporting dates are not invented UTC instants. Open cycles and rest periods permit a missing end. Relationships refer to stable entities or explicit unresolved source references; late-arriving linked records must not require fabricated values.

A scalar measurement carries metric code, numeric value, unit, measurement method, aggregation kind (point/mean/minimum/maximum/interval sum), context, and its time support. Category intervals and sequences have dedicated types; they are not numeric scores. Cumulative samples are distinct from instantaneous quantities and day summaries. Characteristics and effective-dated profile values remain distinct from measured samples.

Use seconds, meters, kilograms, kcal, bpm, milliseconds for HRV, degrees Celsius and ratios 0–1 where appropriate. Preserve original units in lineage. Signed values are valid for temperature deviation and applicable deltas; zero is a present value. Finite numeric/range validation is metric-specific, not a global nonnegative rule. Native score scales and categories retain their platform semantics.

Field states distinguish `present`, `not_reported`, `explicit_null`, `not_authorized`, `not_supported`, `pending`, `unscorable`, `invalid`, `not_applicable`, and `conflict`. Future Apple read-permission restrictions must not be inferred from empty query results; preserve unknown access/coverage state when authorization cannot be determined. Field absence in a source patch must not clear a previously known value. Source resource contracts distinguish full objects from patches; the Oura collector requests complete objects and retains presence/null distinctions.

### 5.2 Entity families and platform coverage

| Unified entity | Oura design input | WHOOP design input | Apple Health / HealthKit design input |
| --- | --- | --- | --- |
| HealthProfile and effective-dated characteristics | Personal age/sex and reported height/weight | Profile/body measurements | Characteristics and height/body-mass samples; an actual supplied birth date is distinct from reported age |
| HeartRate and HeartRateEstimate | Samples, sleep summaries and resting estimates | Cycle statistics and resting HR | Samples and behavior estimates |
| Observation | Sleep HRV and respiration, SpO2, temperature deviation, VO2max, cardiovascular age | RMSSD, respiratory rate, SpO2, absolute skin temperature | Quantity samples including SDNN, respiratory rate, oxygen saturation, body mass and temperature |
| CategoryEvent / CategoryInterval | Tags and classifications where appropriate | Activity/assessment categories | Category samples, including sleep states and mindfulness; future symptoms fit the type pattern |
| SleepEpisode and SleepStageInterval | Main sleep/naps, durations and staged signals | Sleep/naps, stages and no-data duration | In-bed and sleep-stage category intervals; an episode can be derived with explicit grouping provenance |
| SleepAssessment | Oura score, efficiency and contributors | Sleep performance, consistency, efficiency and scoring state | Derived assessments only when an explicit algorithm exists; no invented native score |
| WorkoutSession and linked measurements | Workout intervals/activity/distance/kcal | Workout, sport, strain, heart-rate zones | Workout events/statistics, pause/resume or segments, and associated samples |
| DailyActivity | Dated steps, energy, activity times/score | Only explicit natural-day derivation; cycle totals stay in cycles | Activity summaries or explicitly derived daily totals under a timezone/aggregation policy |
| PhysiologicalCycle | Optional relationship context; no forced synthetic cycle | Open/closed cycles, cycle strain/energy/step_count | Optional related context; calendar-day records are not forced into WHOOP cycles |
| RecoveryAssessment | Readiness and contributors | Recovery tied to cycle and sleep; calibration and score state | No fabricated native recovery score; future explicit derivations have their own algorithm ID |
| WellbeingAssessment | Stress and resilience categories/scores | Platform assessments if supplied | Relevant category/measurement evidence; no assumed equivalent Oura score |
| MindfulnessSession | Session intervals, mood and linked signals | No invented counterpart | Mindfulness category intervals |
| Annotation / RestPeriod / SleepRecommendation | Tags, rest mode, bedtime recommendations | Source-defined needs/annotations when available | Relevant category/metadata inputs or explicit derivations; no invented counterpart |
| SignalSeries / SignalSample | HRV, motion counts and movement classifications | Only signals actually exposed by future APIs | Irregular/regular quantity or categorical samples and series types |
| MeasurementGroup and EntityRelation | Sleep/session grouping and linked evaluations | Cycle ↔ sleep ↔ recovery/workout links | Correlation/sample grouping and workout-associated samples |
| DeviceSnapshot / DeviceObservation | Ring configuration/battery | Device metadata if exposed | Device and producer metadata; device facts remain outside physiological metrics |

This is a model-coverage design, not a promise to implement every HealthKit data type or populate future-platform fields this round. Oura-required entities/fields are implemented first. Typed metric/category/relationship/series contracts leave room for future domains. ECG waveforms, routes and clinical documents need explicit specialized entities and a separate connector design; do not squeeze them into scalar payloads or build empty repositories for them now.

### 5.3 Cross-platform distinctions that affect schema

- **HRV:** Apple HealthKit documents SDNN; WHOOP supplies RMSSD. These have different metric/method identities. Oura HRV retains its documented method or an explicit source-method unknown state; never substitute or average these merely because all use milliseconds.
- **Sleep:** retain in-bed, awake, asleep-unspecified, source-defined light/core, deep, REM and unknown/no-data distinctions. Preserve the original source category/method. Apple in-bed intervals overlap stage intervals; they must not be added together as sleep duration. A proposed light/core correspondence is a versioned mapping, not a claim of identical algorithms. Stage totals and episode time form a consistency group.
- **Calendar versus cycle:** a WHOOP cycle can cross natural days and remain open. Its steps/strain/energy remain associated with that cycle; never label cycle totals as midnight-to-midnight daily totals.
- **Energy:** retain active/basal/total and workout/cycle/day context. WHOOP kJ converts to kcal by dividing by 4.184 with lineage; overlapping imported samples must not be summed across channels.
- **Scores and states:** Oura readiness/sleep scores and WHOOP recovery/performance/strain retain distinct fields/scales. WHOOP pending/unscorable states cannot become zeros; Apple has no assumed equivalent readiness score.
- **Origin and duplicate imports:** Apple Health is an aggregation channel and may contain Oura/WHOOP-written records. Record both acquisition channel and original producing app/device/source identity, plus external/sync IDs where supplied. Apple producer software version is not a monotonic measurement revision. Prefer verified shared upstream/origin IDs for duplicate linkage; ambiguous similar records remain separate and flagged. Do not count imported copies as independent physiological evidence.
- **Relationships:** preserve cycle/sleep/recovery links, workout-associated measures, and correlation groups rather than flattening everything by date. Relationships can resolve after the related record arrives.

### 5.4 Integration and provenance

The unified model is the result of per-channel mapping followed by Merge, even when only Oura is enabled. Merge inputs are persisted projected candidates from relevant committed channel revisions, not just the latest network page. Same-source stable object IDs preserve event IDs through corrected times; one-to-many mapping uses stable semantic child paths.

First match entities using verified identity/relationship evidence, then select compatible fields/consistency groups. Do not automatically fuzzy-merge distinct workouts or naps. Future cross-platform matching has versioned policies; uncertain matches remain independent. Source-specific scores can coexist in one assessment context without overwriting one another. Never sum duplicate steps, energy, sleep durations or strain across channels. Aggregations first choose compatible source coverage; ambiguous imported copies stay visible as records but cannot silently increase a combined total. Return unresolved coverage when a safe selection is impossible.

Per-field lineage includes channel/source/producer, connection/resource/upstream ID, immutable channel revision, archive/hash/path, source and model versions, mapper/transformation version, Merge/policy version and selection reason. A numeric conversion or derived sleep total records its formula and all contributing revision references. Selection must use compatible method/context/time semantics, not a single platform-wide precedence alone.

New full-object revisions that remove a previously mapped child require explicit projection withdrawals in the same integration transaction. This withdraws an old derived candidate, not proof that the upstream object was deleted. Empty pages/objects absent from a range never imply upstream deletion. Apply actual tombstones only from documented deletion evidence; the future Apple anchor protocol can carry explicit deletions, but Oura collection emptiness cannot.

## 6. Complete Oura collection and unified mapping inventory

All columns below imply complete typed **channel** persistence first. Unsupported unified interpretations do not reduce collection completeness.

| Oura resource | Channel payload | Main unified projections |
| --- | --- | --- |
| daily_activity | All activity fields, contributors, MET/class series, source date/timestamp and goals | DailyActivity, documented series and activity assessment fields |
| daily_sleep | Score, contributors, date/timestamp | SleepAssessment |
| sleep | Full sleep object, physiology, nested readiness, movement/stages/series and ring/algorithm metadata | SleepEpisode, SleepStageInterval, SleepAssessment, HeartRate points and summary, main sleep HeartRateEstimate when a minimum exists, HRV and respiratory Observations, HRV and movement series |
| daily_readiness | Full readiness, contributors and temperature fields | RecoveryAssessment and temperature-deviation Observations |
| heartrate | Timestamp/unix timestamp, bpm, source | HeartRate point with source context in lineage |
| daily_spo2 | SpO2 aggregate, disturbance index and source date | SpO2 Observation and documented breathing assessment |
| daily_cardiovascular_age | Age, pulse-wave velocity and source date | Cardiovascular-age and velocity Observations with verified units |
| vO2_max | Full VO2 record/date/timestamp | VO2max Observation |
| workout | Activity, time, kcal, distance, intensity/label/source | WorkoutSession and measurements |
| daily_stress | Category and stress/recovery durations | WellbeingAssessment |
| daily_resilience | Category and all contributors | WellbeingAssessment |
| session | Type, mood, intervals, HR/HRV/motion series | MindfulnessSession, HeartRate points, HRV and motion series |
| tag, enhanced_tag | Full codes/text/comments/custom names and dates/times | Annotation with original labels preserved |
| rest_mode_period | Full period and nested episodes, dates/times and tags | RestPeriod and documented related events |
| sleep_time | Status, recommendation and date-relative optimal window | SleepRecommendation |
| personal_info | Full personal response including email and platform ID | HealthProfile; email/platform account identity remain channel metadata |
| ring_configuration | Full configuration, source ID/setup time and firmware/hardware | DeviceSnapshot |
| ring_battery_level | Timestamp, charging/context and level | DeviceObservation |

Deliver a field-by-field mapping inventory generated/reviewed against the preserved Oura schema. Every known field is classified as unified-mapped, channel-only with a semantic reason, or non-health metadata. Unknown new fields stay in channel storage and archives. Unclear signal encodings remain channel-only until their decoder is verified; no incomplete collection or fictitious normalized values. Private source model parsing and public mapping versions are separate.

## 7. Windows, resource selection and synchronization modes

Public requests select owner/connection, mode, nonempty `items`, DateRange or TimeRange, and optional timezone/overlap. Omitted `items` selects all 19 registered Oura resources; unknown names and incompatible combinations fail before network access. Expose supported resource/window/mapping capabilities through `sources()`.

```python
ops.sync.run(account_id='self', connection_id=connection_id,
             mode='range', start='2026-11-01', end='2026-12-01',
             items=('daily_activity', 'sleep', 'heartrate'))
ops.sync.run(account_id='self', connection_id=connection_id,
             mode='full', start='2020-01-01', items=('sleep',))
ops.sync.run(account_id='self', connection_id=connection_id,
             mode='incremental', items=('sleep',), overlap_days=7)
```

Public intervals are `[start,end)`. DateRange filters reporting dates using Oura `day` or a resource's documented equivalent; retain actual event timestamps separately. TimeRange requires timezone-aware instants. Mixed selections that include reporting-date resources require DateRange, avoiding invented timestamp semantics for daily scores. For DateRange sample/event boundaries use an explicit timezone, default UTC, persisted in the plan. Preserve source offsets without inventing an IANA timezone.

CLI date ends are inclusive and convert to exclusive next day; timestamp ends remain exclusive. Reject mixed date/timestamp arguments. For date-filtered event resources, record their source selection semantics, preserve complete returned objects, and apply the request's documented selection rule. Expanding transport boundaries must not truncate nested samples or remove source fields during channel persistence. Unified query filters are separate from collection membership.

| Mode | Start | End | Meaning |
| --- | --- | --- | --- |
| range | Required | Required | Collect selected windows, persist channel models, then integrate |
| full | Required historical start | Optional, latest by default | Backfill through a single captured latest boundary; no guessed beginning-of-history date |
| incremental | Per-resource durable acquisition checkpoint | Optional, latest by default | Collect checkpoint minus lookback through captured latest and drain pending integration |

Capture latest once per run. Date resources include the current reporting day, whose results remain provisional; timestamp resources stop at that captured instant. Current snapshots (`personal_info`, `ring_configuration`) fetch once per run, ignore historical filters explicitly, and claim no historical coverage.

Ranged incremental synchronization requires an initial successful channel collection baseline for each selected resource. Missing baselines fail planning with named resources; snapshot resources need none. Track successful collection intervals and contiguous checked-through boundaries per owner/connection/resource/window-kind/timezone. Disjoint future ranges do not leap over a failed gap. Empty successful slices count as checked, but never prove final source completeness. Default overlap is seven days, a nonnegative integer; older corrections need explicit range/full backfill.

**Two progress values are essential:** `collected_through` advances only after complete channel page/slice persistence; `integrated_through` advances only after all corresponding projections are committed. They can differ. Incremental collection can move from its durable channel checkpoint while older pending projections are recovered from stored revisions. Never claim unified freshness from collection progress alone; no global maximum across resources. Date/timestamp results identify their boundary kind. Queries return pending integration and coverage/freshness independently. Integrated coverage means all projections supported by the active mapper are complete; it does not mean every channel field has a unified equivalent. Channel-only/unsupported field coverage remains explicit even after a successful integration.

## 8. Strictly serial automatic pagination and bounded work

Pagination serves both platform per-request limits and bounded latency/memory. A date slice alone does not guarantee a small response, and an API cursor alone does not prevent a very large historical query. Use both as supported by each resource.

The execution order is fixed: iterate resources in registry order, iterate time slices, then consume each slice's cursor pages **one at a time**. Only one Oura data request and one page's decode/persist/map work may be active for the run. Do not create async page tasks, parallel resource requests, or prefetch the next page while mapping. A per-connection run lease prevents overlapping runs from creating concurrent data fetches for that connection; refresh is serialized within it. Other owners can be handled by separate explicit runs without changing this run's serial pipeline.

Default maximum date slice is 21 days (a conservative OuraApp-derived client policy, not an asserted platform maximum). Use one-day slices for dense datetime sample resources (`heartrate`, `ring_battery_level`). Retain per-resource smaller limits in the registry where official evidence requires them. Snapshot resources still follow cursor pagination if offered. Never invent a `limit`/page-size argument absent from the endpoint schema; use supported limits if a future resource provides them.

For each page:

1. Build an allowlisted endpoint with resource-specific date/datetime filters; allocate acquisition identity before the request.
2. Read at most a 16 MiB page budget with a 30-second total request/read deadline (not merely an idle socket timeout), preserving exact response bytes. No redirects with bearer credentials. Incomplete/truncated bodies never count as successful pages.
3. Persist the encrypted exact-byte archive before business parsing. Parse one bounded page, commit its complete channel records plus receipt/outbox, then run mapping/integration over bounded revision chunks.
4. Record success or durable integration failure, release response/decoded structures, and only then issue the next page. Mapping failures retain a disk backlog and do not require keeping earlier pages in memory.
5. Continue until the API reports no next token; only then complete the slice. Retain original filters on every cursor request. Reject malformed/repeating/cyclic tokens, including cycles separated by empty pages; an empty page with a fresh token is not terminal. Do not follow arbitrary next-page URLs.

A cursor chain has a 10,000-page budget per resource slice. Track cursor fingerprints in durable slice bookkeeping rather than an ever-growing in-memory set; cursors are not logged. Use sequential read/keyset chunks from the channel store and bounded signal sample chunks. No `list(all_pages)`, whole-window dictionary, full-dataset remapping, or all-owner candidate load on each page. Memory is bounded by a page, an integration chunk and the affected group, not run length. Large entity series are stored separately and referenced by ID.

When a request times out or exceeds the page-byte budget, abandon that incomplete cursor chain and bisect the logical date/instant slice serially: date slices to at least one day; datetime slices to at least one minute. Previously committed pages remain valid and retries deduplicate their objects. Restart each smaller child without a stale parent cursor. Child completion replaces the unfinished parent's coverage, without treating a partially collected parent as complete. If even the minimum slice/snapshot page is too large, return an explicit recoverable size/timeout failure; do not silently truncate. This bounds retries without promising to fix platform responses that cannot be partitioned further.

Retry idempotent GETs for transient network/429/5xx failures up to three attempts, with at most 30 seconds of retry-sleep budget per resource run. Respect safe Retry-After/reset headers; stop retryably if the required delay exceeds budget. Inject transport/time/sleep for tests. Bisection and retries share the same three-attempt-per-window failure budget and a maximum split depth of 16; they cannot form an unbounded retry tree. Malformed completed 200 bodies are archived and fail parsing, not endlessly retried as empty data. 403 may mean permission or subscription, so do not label every 403 as missing consent.

Collection and mapping are serial but must not hold the runtime writer lock during HTTP or backoff. Lock only lease/state decisions, archive publication, credential rotation and transactions; recheck owner, connection generation/status and acquisition order before publishing late responses. Build Merge input from affected groups outside long SQLite write transactions, then validate its captured baseline before commit. Purge/cancel fences prevent an in-flight response or a queued projection from restoring removed data.

## 9. Transactions, recovery, identity and deletion

Use two local transactional boundaries:

- **Channel transaction:** record revisions/current heads + page receipt + acquired coverage updates + mapping outbox entries commit together after archive persistence. A failed parse/commit cannot advance collection. A complete slice requires terminal-page evidence and all page receipts, including empty pages.
- **Unified transaction:** projected candidate changes/withdrawals + integrated source-head references + Merge results + field lineage + integration receipt commit together. A mapping/Merge/core failure cannot advance integrated coverage or replace previously integrated heads. Channel data already committed remains intact.

Use a unique projection receipt based on channel, owner, connection, record key, immutable channel revision and mapper version; batching can add a manifest of those keys. After the core commit, acknowledge the outbox separately. If the process dies between commit and acknowledgment, replay finds the core receipt and acknowledges without duplicating entities. If the channel commit succeeds before Engine learns of it, the outbox exposes the work. No cross-database atomicity is claimed.

The channel revision referenced by pending work is immutable. Mapping does not accidentally read whichever mutable channel head is newest. A projection order check prevents older revisions from replacing newer integrated heads; safely superseded work receives an explicit receipt/disposition. A repeated identical upstream object does not change its semantic channel revision or unified data revision merely because archive IDs changed. Cross-channel Merge uses latest **integrated** candidate states, never silently incorporates a newer uncommitted mapping.

Recovery is local-first: scan orphan archives and register/ingest independently valid pages; read channel outboxes and replay pending projections; acknowledge already integrated work; reconcile both coverage values from receipts. Mapping recovery does not call the platform or require a usable access token. A broken archive-to-channel conversion remains a collection-stage error; a broken mapper leaves queryable channel data but unchanged unified results. An interrupted cursor chain cannot infer completion from missing pages; resume by refetching its unfinished logical slice, unless a resource contract explicitly guarantees reusable cursors.

All records, revisions, outboxes, manifests, receipts, leases, cursors, source heads and queries are owner/connection scoped. `self` remains the actor. A source object has stable channel identity; mapper child keys and unified group identity are independent of corrected event times and acquisition page boundaries.

Purge blocks collection/integration first, then removes relevant unified contributions and reintegrates surviving channels, and clears channel health rows/revisions/outboxes/checkpoints plus archives and registered outputs. Maintain a durable suppression fence until all cleanup stages finish. Authentication store/grant revocation remains a separate boundary. No deletion inferred from a partial range, empty page or missing object. The new health schema can replace legacy synthetic structures without a compatibility layer, but no default runtime reset, credential removal or silent data destruction is authorized.

## 10. Consent, token lifetime and CLI

Keep default `oura bind` identity-only; add an explicit `--items` consent extension and include identity permission to verify the same platform user. Show requested categories in the user-controlled terminal. Match modern/legacy scopes and token endpoints using official evidence, retaining raw granted scopes and unknown scope state. Do not auto-open OAuth from a sync failure. Unavailable resources return classified per-resource results rather than fabricated empty health data.

Link handles access-token expiry and one-shot 401 refresh/retry. Refresh against the saved server pair, serialize per binding, durably mark the attempt, and atomically save the replacement access/refresh pair before use. Oura refresh tokens are single-use: ambiguous exchange outcome or a crash before replacement persistence requires reauthorization, not blind reuse. Credential refresh cannot publish plaintext secrets into channel records, archives, logs or results. Real authorization, refresh and health collection require separately authorized user execution; tests use synthetic platforms and temporary keys/stores.

Use the existing installed `health-weave` console script with `oura sync` plus generic `sync` mode/items support. It selects the existing caller/default without creating accounts, preserves explicit owner selection, and rejects demo keys for Oura. Proposed commands, with inclusive CLI date ends:

```sh
health-weave oura bind --account self --items daily_activity,sleep,heartrate
health-weave oura sync --account self --mode range --start 2026-11-01 --end 2026-11-30 --items daily_activity,sleep,heartrate
health-weave oura sync --account self --mode full --start 2020-01-01 --items sleep
health-weave oura sync --account self --mode incremental --items sleep --overlap-days 7
```

Results contain run/caller/owner/connection IDs, selected resources, mode, captured latest boundary/effective windows, page/record counts, collection status, integration status, pending projection counts, collected/integrated boundaries, mapper coverage and safe errors. `succeeded` means all selected resources collected and integrated for the requested operation; retained channel data with failed mapping is `partial`, and must not look like unified success. Collection/integration status is explicit even when there are no mapped entities. A failed or partial run exits nonzero. Progress is English on stderr; stdout is one JSON document, excluding raw health values, response bodies, secrets, cursors and raw exceptions.

Unified health/device queries use new Language models through ToolChain, with entity-specific filtering, bounded pagination and explainable provenance. A dedicated internal/source diagnostic may inspect channel records only through explicit public scope checks; ordinary reports/analyzers continue consuming unified data. No SKILL-specific command facade or consumer instruction update is part of this round.

## 11. Implementation sequence and acceptance

After design approval, write the implementation plan around these complete units:

1. New unified model/envelope/relationship/series contracts informed by all three sources, field/unit validation, and the explicit channel revision interface. No legacy Observation compatibility work.
2. Complete Oura resource models, channel store/revision/outbox transactions, encryption and exact-byte archive contracts.
3. Serial registry-driven collector, resource windows/cursor pagination, bounded memory/latency, retry/bisection and independent acquisition progress.
4. Oura channel-to-unified mapper, cross-source-ready Merge, projected source heads, stable IDs/withdrawals, core integration receipts and recovery/progress reconciliation.
5. Consent/refresh, CLI and synthetic end-to-end checks, updated design/guide/runtime documentation. Rework demos/analyzers/tests against new contracts as necessary; leave SKILL unchanged.

Required verification scenarios:

- Complete 19-resource channel persistence, every known/nested field retained, unknown additive fields/enums retained, full field-presence semantics, channel-only metadata and undecodable signals preserved.
- Sequence assertions prove archive persistence precedes channel commit and mapping reads committed channel versions; prohibit direct HTTP-to-unified paths.
- Channel success followed by mapping/Merge/core failure: data survives, collected progress can advance, integrated progress cannot; offline remapping/recovery needs no network.
- Crash between archive and channel receipt, channel commit and Engine notification, core commit and outbox acknowledgment; repeated recovery is idempotent and independent resources recover separately.
- Three-platform synthetic model cases: WHOOP open cycle/step context/score state and kJ conversion; HealthKit SDNN, overlapping in-bed/stage intervals, category/correlation/source metadata; Oura-specific scores and physiology. These are model/Merge tests, not connector implementation.
- No conflation of SDNN/RMSSD/unknown HRV, absolute/deviation temperature, native/cycle/day energy, instantaneous/cumulative values, or native scores; zero/null/missing/pending and signed values remain distinct.
- Verified imported-source IDs prevent counting an Oura record again through an Apple channel; absent reliable origin identity produces a duplicate warning without silently collapsing records.
- Serial execution across multiple resources/slices/pages with maximum in-flight page work equal to one, no prefetch, bounded chunk reads and a large synthetic run whose retained memory does not scale with total pages.
- Empty nonterminal pages, malformed/repeated/cyclic cursors, terminal empty pages, API request-size constraints, one-day dense slices, timeout/byte-budget bisection, minimum-window failure, retry/split budgets, and cursor abandonment/deduplication.
- Independent resource baselines, latest boundary captured once, DateRange/TimeRange and offset/DST semantics, seven-day lookback, disjoint intervals/gaps, snapshot semantics and separate collected/integrated coverage.
- Stable IDs across corrected times, exact duplicate acquisitions, old revision replay, conflicting same-key samples, mapping child withdrawals, explicit tombstones and no deletion inferred from empty ranges.
- Owner/actor/connection isolation, keys/encryption, archive/store failure, purge during fetch or pending mapping, no lock held across HTTP/backoff, no resurrection after cleanup, and no secrets/health bodies in normal logs.
- Modern/legacy consent differences, partial/unknown scopes, expiry/401/403/429/5xx, one-use refresh ambiguity, per-connection run lease, and no accidental real-platform requests.
- CLI range/full/incremental outcomes, per-stage errors, explicit owner/default caller, English stderr/JSON stdout, partial/failure exit codes and safe unsupported legacy health-state handling without deleting Accounts/auth.

Before implementation delivery run focused suites, `.venv/bin/python -m unittest discover -s tests`, `.venv/bin/python -m pip check`, installed CLI checks and the updated synthetic demo. Inspect report/manifest, design/guide links and diff/staged contents; commit logical changes locally. Real-platform tests remain separately authorized. For this design-only revision, validate document links, resource coverage, internal consistency and the diff; do not run unrelated live-platform operations or update SKILL.
