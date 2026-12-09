# Oura synchronization and unified health entities

Status: proposed for user review, 2026-12-09. This document does not describe implemented capabilities. Implementation and the implementation plan start after design approval. Consumer SKILL changes are explicitly excluded from this round.

## 1. Objective and evidence

Implement selectable-resource synchronization over explicit time windows, then compose full and incremental synchronization from the same operation. Provide an installed command-line entry point and synthetic tests. Preserve Account ownership, encrypted raw evidence, public ToolChain access, idempotency, and recoverability throughout.

The working tree was clean before this design. Current code implements Oura binding, two scalar Observation metrics, one Observation merge adapter, encrypted raw archives, and range-only synthetic synchronization. `pyproject.toml` is at 0.1.6; runtime documentation still describes older releases. The latter must be reconciled with implementation, without claiming planned capabilities as current.

References inspected:

- [Source integration](../../agent-guides/source-integration.md), [architecture contracts](../../agent-guides/architecture.md), [runtime security](../../agent-guides/runtime-data.md), [applications](../../agent-guides/applications.md), and [verification](../../agent-guides/verification.md).
- [Target health model](../../design/health-model.md) and [current runtime](../../design/runtime.md).
- OuraApp `core/core/record/sync.py`, `core/link/oura_v2/api.py`, and collection/schema definitions. Reuse its resource classification, two-level pagination, per-resource progress, and seven-day overlap concepts. Do not copy its platform-shaped live JSON database or accumulation of all pages in memory.
- [Official v2 documentation](https://cloud.ouraring.com/v2/docs) points to [OpenAPI 1.43](https://cloud.ouraring.com/v2/static/json/openapi-1.43.json). On 2026-12-09 the public bytes matched the repository snapshot SHA-256 `235e5f2f762756fc37ea24a894d184a4cdb92743c7d2b909b13ace924bd8a73d`; API version is 2.0. Keep the snapshot unchanged.
- [Official authentication guidance](https://cloud.ouraring.com/docs/authentication) documents consent, required User-Agent, and single-use refresh tokens. [Modern discovery](https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous/.well-known/openid-configuration) was read directly and advertises `extapi:` health scopes and the refresh-token grant.

The official snapshot exposes date/date-time resource filters and `next_token`. It does not specify a universal maximum page size or universally clear date-end inclusivity. Twenty-one-day request slices are a conservative client default inherited from OuraApp, not an asserted platform limit. Use overlapping boundary requests and local filtering/deduplication to avoid depending on ambiguous inclusivity. Official rate-limit guidance uses `Retry-After` and per-token/per-application limits; do not hard-code a historical requests-per-minute claim.

## 2. Scope and alternatives

Recommended scope: all 19 ordinary usercollection resources in snapshot 1.43. Health resources receive public typed models; ring resources receive separate public device models. This scope is proposed, pending the user's resource-scope choice.

Alternatives considered:

1. Extend only scalar Observations: smaller initial change, but cannot represent sleep episodes, training sessions, assessments, or date semantics faithfully.
2. Archive all resources with minimal mapping: preserves evidence, but does not deliver useful unified queries for most requested data.
3. **Recommended: complete collection with explicit typed mapping coverage.** Implement the public entities needed by these resources; leave unknown upstream fields in archives and report their mapping status. Do not promise that every raw field already has a public business equivalent.

This round does not implement WHOOP, webhooks, scheduled synchronization, cross-source fuzzy event matching, manual event merging, reports for every new entity, historical mapper upgrades, or consumer SKILL changes. Real account authorization, refresh, and health collection are not development/test actions; they require separate explicit user authorization.

## 3. Responsibilities and public contracts

Language defines validated public entities, resource-selection and window types, field states, and synchronization results. Engine plans requests, records per-resource progress, invokes Link, applies Merge results, and owns commit/recovery. Only Oura Link owns scopes, token refresh, HTTP, pagination, source identities, and raw mapping. Applications call ToolChain; they never read adapter stores or pass access tokens.

Proposed public calls:

```python
ops.sync.run(account_id='self', connection_id=connection_id,
             mode='range', start='2026-11-01', end='2026-12-01',
             items=('daily_activity', 'sleep', 'heartrate'))
ops.sync.run(account_id='self', connection_id=connection_id,
             mode='full', start='2020-01-01', items=('sleep',))
ops.sync.run(account_id='self', connection_id=connection_id,
             mode='incremental', items=('sleep',), overlap_days=7)
```

`items` is a nonempty validated resource list; omission selects the source's advertised default list (all 19 registered resources for Oura). Duplicates normalize once. Unknown names and incompatible options fail before network access. Existing synthetic range calls retain their behavior and do not acquire fictitious Oura capabilities. `sources()` advertises selectable items, window kinds, mapping status, supported modes, and defaults.

Preserve the existing SourceAdapter contract for synthetic and injected third-party components. Add an optional, validated synchronization capability for selection/planning and resource-level fetch. Do not change every existing `fetch(connection, window)` implementation to accept unsupported arguments. New public type fields have compatible defaults; existing Observation constructors, tests, injected merge adapters, and archived demo batches remain readable.

Generalize Engine candidate/merge handling to typed health/device payloads and explicit entity types. Keep the legacy Observation candidate entry path compatible. New merge components are explicitly assembled in `adapters/plugins.py`. Queries decode validated Language types rather than returning arbitrary dictionaries. `health.query(entity=...)` supports the added health entities; device queries use a distinct public operation. Default Observation queries and the resting-heart-rate analyzer retain their current meaning. Extend `health.explain` to find all supported health entity types.

## 4. Time and mode semantics

Public windows are half-open `[start, end)`. Add `DateRange` for reporting dates alongside existing timezone-aware `TimeRange`.

- A date-only request filters dated resources using the original Oura `day` or documented equivalent. It must not invent an event timestamp at midnight UTC.
- Timestamp requests retain exact instants, normalize to UTC, and require offsets. Timestamp-only selections can use TimeRange. A mixed request including reporting-date resources requires DateRange; reject an ambiguous mixed instant request with guidance.
- For a DateRange, fetching sample/event resources derives instant boundaries using an explicit request timezone, default UTC. Persist that choice. Preserve source offsets separately; never infer an IANA timezone from an offset.
- CLI date `--end` is inclusive and converts to the public exclusive next day. CLI timestamp `--end` is exclusive. Help and result metadata state both requested and effective boundaries. Reject mixed date/timestamp inputs.
- `personal_info` and `ring_configuration` are current snapshots without historical filters. Fetch them once per run, label their snapshot semantics, and never claim historical coverage for them.

Modes compose one range planner:

| Mode | Start | End | Behavior |
| --- | --- | --- | --- |
| range | Required | Required | Fetch only selected resources/windows |
| full | Required historical start | Optional | Backfill selected resources through captured latest time/day; no invented beginning-of-history date |
| incremental | Per-resource checkpoint | Optional | Revisit checkpoint minus overlap, then fetch through latest |

Capture the latest boundary once when planning a run. Date resources include the current reporting day; timestamp resources stop at the captured current instant. A current day's response is provisional and may change. A checkpoint means successfully checked coverage, not a promise of final scores, source completeness, or that the user's ring has uploaded all data.

Incremental requires a successful initial range/full baseline for every selected ranged resource. If any baseline is absent, reject planning before network access and identify the missing resources. Each resource retains its own start/checkpoint; do not collapse resources to the maximum global timestamp. Snapshot resources need no historical baseline and refresh once per run.

Track successful coverage intervals, including empty successful windows. Maintain a baseline floor and contiguous checked-through boundary per owner/connection/resource/window-kind/timezone. A later disjoint range cannot leap over a failed gap. Default overlap is seven days and must be a nonnegative integer. Older corrections outside that lookback require an explicit range/full refresh; this limitation appears in help and runtime documentation. Reject future boundaries for modes advertised as through-latest, and reject ends before a resource's planned start.

## 5. Pagination, requests, and bounded retries

Oura Link keeps a static resource registry with endpoint, response shape, date/datetime/snapshot category, consent family, and mapper version. Resource names are allowlisted, never interpolated from arbitrary input.

For each selected ranged resource:

1. Lazily split the logical window into at most 21-day date slices or equivalent instant slices. Keep at most one response page and its mapped candidates in memory for collection.
2. Fetch each slice using its resource-specific filter names. Request the shared end boundary conservatively; locally filter to the desired half-open interval and deduplicate repeated boundary records. Preserve request context for replay.
3. Follow every `next_token` until missing/null/empty, retaining the original filters on every request. Never follow an upstream-provided URL. Reject malformed or repeated nonempty tokens, including multi-token cycles; allow empty pages that still have a valid next token.
4. Archive each successful raw response before parsing/mapping can expose candidates. A malformed successful response remains recoverable diagnostic evidence and cannot count as a completed page.
5. Register/apply each archived page. Only mark a slice complete after its terminal page was observed and every page applied successfully.

No configurable page-size parameter is invented for endpoints lacking one. A default limit of 10,000 pages per resource slice prevents endless chains of distinct cursors and returns an explicit incomplete-resource error. A default 16 MiB response byte budget fails explicitly instead of silently truncating; oversized bytes never yield a successful page receipt. The collection transport must be separate from the current OAuth helper's one-megabyte JSON parser, which discards exact raw bytes.

Set User-Agent from application version. Do not forward bearer headers through redirects. Keep tokens, cursor values, response bodies, personal values, and credential-bearing URLs out of normal logs/results. Safe progress contains resource, slice/page counts, counts of mapped entities, and status only.

Retry idempotent GETs for transient network failures, 429, and retryable 5xx with at most three attempts per GET and a total retry-sleep budget of 30 seconds per resource run. Prefer safe parsed `Retry-After`/reset headers and stop with a retryable result when the required delay exceeds budget. Inject clock/sleep/transport for deterministic tests. A malformed 200 response is a mapping/protocol error, not an endlessly retried empty result. Treat 401 as expired/invalid credentials and 403 as unavailable permission/subscription; do not mislabel every 403 as missing scope.

## 6. Typed entities and mapping matrix

Follow the existing target health-model names and unit conventions. Add only fields with identified upstream semantics. Keep platform-specific algorithm scores explicitly prefixed; a readiness contributor named `resting_heart_rate` is a score and must never become a bpm Observation.

| Oura resource | Public entity/mapping |
| --- | --- |
| daily_activity | DailyActivity: reporting date, steps, activity/total kcal, documented activity durations, Oura activity score and contributors |
| daily_sleep | SleepAssessment: reporting date, Oura sleep score and contributors |
| sleep | SleepEpisode, associated SleepAssessment, physiological Observations, and documented SignalSeries/SignalSample fields |
| daily_readiness | RecoveryAssessment: Oura readiness score/contributors; separate temperature-deviation Observations |
| heartrate | Heart-rate Observations with sample context/source method; never automatically resting heart rate |
| daily_spo2 | SpO2 Observation (ratio, upstream percent divided by 100), breathing-disturbance assessment field |
| daily_cardiovascular_age | Cardiovascular-age and pulse-wave-velocity Observations with explicitly documented units |
| vO2_max | VO2max Observation with documented unit and source reporting date |
| workout | WorkoutSession: time interval, activity, kcal, meters, source intensity/label |
| daily_stress | WellbeingAssessment: Oura daily category, high-stress and high-recovery durations |
| daily_resilience | WellbeingAssessment: Oura resilience level and contributor scores |
| session | MindfulnessSession and documented heart-rate/HRV/motion series |
| tag, enhanced_tag | Annotation with original tag code/text, dates, actual event times, and optional end |
| rest_mode_period | RestPeriod with source dates/times, open end, and documented episode details |
| sleep_time | SleepRecommendation with source status, recommendation and date-relative optimal window |
| personal_info | HealthProfile snapshot: reported age, height, weight, biological sex; omit email from live health profile and never infer birth date |
| ring_configuration | DeviceSnapshot, including device identity and documented configuration fields |
| ring_battery_level | DeviceObservation: level/charging/context; never a physiological Observation |

Sleep physiology uses distinct metrics for sleep mean heart rate, sleep minimum heart rate, HRV, and respiratory rate. Oura HRV is not asserted interchangeable with another platform's RMSSD without confirmed measurement semantics. Scalar measures retain source context, date, and offset. Classify every known upstream field in a mapper coverage table as mapped, archived-only with a stated reason, or non-health metadata. Unknown fields remain archived and contribute only safe unmapped-field counts.

Nested arrays are not copied into a platform-shaped `extra` dictionary. Implement typed series for documented time axes, intervals and categorical sleep stages, retaining missing samples and quality. Invalid required identity/time makes that page fail; do not silently skip it and advance coverage. Unsupported/ambiguous signal encodings remain explicitly archived-only until their decoding semantics are confirmed. This classification must be visible in resource descriptions and delivery notes.

Field states distinguish missing, explicit null, zero, pending, unscorable, invalid, not-supported, and unauthorized. Optional fields have explicit states; do not turn null into zero. Record-level absence due to 403 belongs in resource coverage, not a fabricated record. Each mapped field records archive identity/hash, JSON pointer, mapper version, and transformation (including identity). Core data stores only typed mapped payloads and evidence references, not duplicate raw responses.

## 7. Identity, updates, and Merge

Source keys include connection, resource, upstream object ID, and a stable child path for one-to-many mappings. Heart-rate rows without IDs use timestamp plus documented source context; battery rows use timestamp and their device context when available. Same-key conflicting duplicates within one acquisition are explicit conflicts; exact repeats are idempotent.

Oura collection documents generally lack a monotonic upstream revision. Do not pretend a fetch timestamp is a platform revision. Persist an owner/connection-scoped monotonic acquisition sequence in archived request context before issuing the fetch. Use that sequence as local observation order, with a documented `revision_basis=acquisition` in lineage. Replay retains the archived order; an older archive cannot replace a newer acquisition. A new acquisition may update a stable source object; unchanged content leaves live entity revisions unchanged. This cannot detect Oura itself returning stale content in a later request, which is a stated limitation.

Event entities use stable source identity for grouping in this round, so a corrected start/end does not create a new event ID. Date assessments use date plus assessment kind and compatible date/timezone semantics. Observation metrics retain their existing semantic grouping. Distinct naps/workouts and unrelated scores remain separate. Cross-source event matching is deferred; generic merge selection must not collapse events merely because dates or boundaries coincide.

Apply Merge separately per entity type, using committed source heads plus incoming changes. Withdrawing a record in one entity type must not withdraw another type. Preserve stable IDs and existing synthetic group-key behavior. Empty collections and objects missing from a range response never imply deletion. Explicit documented deletion evidence can create tombstones; otherwise deletion discovery remains out of scope.

## 8. Archives, commits, checkpoints, and recovery

Extend encrypted archive envelopes with a versioned optional context containing operation/resource-job/slice IDs, resource, logical/slice windows, acquisition sequence, page ordinal, safe pagination-completion facts, and mapper version. Preserve exact raw bytes separately and keep `payload_hash` as their SHA-256. Context integrity is protected by authenticated encryption. Old context-free synthetic archives remain readable. Do not store Authorization headers or secrets in context.

Add core bookkeeping for resource jobs/slices and successful coverage, and typed record storage metadata. Perform an explicit transactional schema migration from current schema 1, preserving Accounts, connections, source heads, old observations, and receipts; reject unknown schema versions safely. Oura's independent store handles its own compatible auth migration.

For each page, commit source heads, typed live records, field lineage, and its applied receipt atomically. For a slice, persist terminal-page evidence and all expected page references; advance coverage only once all receipts are applied. Record terminal completion even for an empty last page. Mapping, archive, or commit failure cannot advance the slice checkpoint. Independent completed slices/resources remain available and recoverable.

Recovery scans archived evidence, registers orphan pages, skips applied receipts, applies compatible pending pages, and reconciles complete slices. It cannot infer end-of-pagination from a missing next page: completion requires explicit terminal evidence. A resource with an interrupted pagination chain can be fetched again for that slice using a new acquisition sequence; no reliance on long-lived cursor validity. Recovery does not need platform credentials for already archived evidence.

Serialize planning/credential rotation/commits under the existing runtime writer lock. Move HTTP waits outside the lock; before applying responses recheck connection status, owner, run generation and acquisition ordering. A purge/cancel prevents a late response from repopulating data. Archive publication and purge must coordinate under the same lock so no orphan response is published after purge. Perform mapping and expensive Merge preparation outside SQLite write transactions, then validate the captured account/source-head revision before commit; recompute on a changed baseline.

Purge additionally removes resource checkpoints, jobs' page bookkeeping, and device live records for that connection. It preserves the existing authorization/non-revocation boundary and never affects another owner. No new state resides in source, packages, or ordinary logs.

## 9. Consent and token lifetime

Keep default `oura bind` identity-only behavior. Add an explicit resource selection for extending health consent, e.g. `oura bind --items sleep,daily_activity,heartrate`. Always include the identity scope needed to verify the same platform user. Reauthorization must preserve connection identity and cannot change the owner. Show requested data categories in the user-controlled terminal; do not open the browser automatically from a synchronization failure.

Translate logical scope families separately for modern and legacy servers, using discovery/official resource evidence. Do not infer endpoint authorization solely from scope names. Known missing granted scopes produce per-resource authorization results; absent granted-scope metadata remains unknown and the endpoint response determines availability. Never interpret an identity-only historical request as proof of health consent. Some newer device/heart-health resources may be unavailable under legacy applications; report resource-specific unsupported/authorization results instead of sending unverified new scopes to legacy servers.

Synchronization includes automatic token refresh inside Link because long full runs and later incremental runs can outlive access tokens. Refresh only against the binding's saved server pair, with a small expiry margin. Persist the replacement access/refresh token pair atomically before using it. Serialize refresh per binding and avoid replaying an obsolete token. Record refresh-in-progress durably before the single-use exchange. If exchange outcome is ambiguous or the process stops before saving the rotated token, mark reauthorization required and never retry the consumed refresh token. Safe refresh failures do not expose token bodies and do not erase an existing usable grant without cause.

A 401 may trigger at most one refresh and one retry of that GET. A 403 cannot trigger refresh loops or automatic reauthorization. Tests use temporary encrypted stores, injected keys and platform doubles; development never reads real tokens.

## 10. CLI and outputs

Use the existing installed `health-weave` console script. Add an `oura sync` wrapper that chooses the existing default caller without creating accounts, and delegates to the same ToolChain operation as generic `sync`. Generic sync gains mode/items options. Both distinguish caller and owner, reject demo keys for Oura, and return a nonzero exit for partial/failed jobs.

Proposed user commands (CLI date ends include the named day):

```sh
health-weave oura bind --account self --items daily_activity,sleep,heartrate
health-weave oura sync --account self --mode range --start 2026-11-01 --end 2026-11-30 --items daily_activity,sleep,heartrate
health-weave oura sync --account self --mode full --start 2020-01-01 --items sleep
health-weave oura sync --account self --mode incremental --items sleep --overlap-days 7
health-weave oura sync --account self --mode incremental
```

The last command selects the advertised default resources and reports missing baselines explicitly. Provide resource discovery through `sources` and CLI help. Use English prompts/errors. Progress goes to stderr; stdout is one JSON document. Results include operation/caller/owner/connection IDs, mode, captured latest boundary, normalized requested/effective windows, and per-resource status/pages/received/mapped/unmapped counts/checkpoints/safe errors. No raw samples, credentials, raw exceptions, or pagination tokens appear in sync summaries.

Update both root README/AGENTS scope summaries, paired relevant task guides, runtime documentation, test index and mapping documentation when implementation is complete. Leave `ops/skills/`, application Skill wrapper and packaged consumer instructions unchanged this round. Shared generic ToolChain operations remain usable through existing Python entry points; no new Skill-specific facade is added.

## 11. Implementation order and acceptance

After approval, create a detailed implementation plan with these testable units:

1. Public health/device/window/field-state types, serialization, entity registry, and backward compatibility.
2. Transactional core migration, typed per-entity query/Merge, stable source identity, lineage, and acquisition ordering.
3. Exact-byte transport/archive context, registry-driven Oura pagination and explicit per-field mapping coverage.
4. Resource planner, contiguous coverage checkpoints, recovery, bounded retries, consent extension and safe token rotation.
5. CLI wrappers/options, application results, documentation and end-to-end synthetic validation. No SKILL update.

Required behavioral tests include:

- Two owners and a family caller; wrong-owner connection/batch/candidate rejection; `self` remains the caller.
- Date versus instant ranges, offset/DST boundaries, inclusive CLI conversion, reporting-date retention, current provisional day, full cutoff captured once.
- More than one time slice and more than one page per slice; empty intermediate pages; no-token terminal pages; malformed/repeating/cyclic cursors; budget exhaustion; exact raw byte hashes and archive-before-map ordering.
- Known per-resource mappings and unit transformations; zero/missing/null/pending distinctions; nested series states; unknown-field classification; readiness contributors never mapped to bpm.
- Repeated sync idempotency; corrected event times keep IDs; old archive replay cannot roll back a new acquisition; duplicate page conflicts; no deletion inferred from emptiness.
- Per-resource baselines/checkpoints and seven-day overlap; disjoint successful windows do not skip failed gaps; successful empty slices count as checked, denied resources do not.
- Page archive/mapping/commit failures; crashes before receipt registration and before checkpoint advancement; recovery without network; independent resource success produces partial status.
- Expiry, one-shot 401 refresh, modern/legacy pairing, partial/unknown scopes, 403 subscription/permission, 429 retry headers, bounded 5xx/network retries, interrupted single-use refresh and concurrent requests.
- Purge during fetch, lock release during slow HTTP, no resurrection of purged data, missing archive keys, encrypted authorization/archive persistence, and absence of real health values/secrets in normal output.
- Schema-1 migration and rollback on migration failure; current synthetic injected components, demo, analyzer, replay, purge and report behavior remain compatible.
- Installed CLI range/full/incremental with platform doubles, selected resources, default caller/explicit owner, help, safe stderr/stdout separation and nonzero partial/failure exit codes.

For delivery run focused suites, `.venv/bin/python -m unittest discover -s tests`, `.venv/bin/python -m pip check`, and the ignored synthetic demo. Inspect report/manifest, documentation links, complete diff and staged content, and locally commit logical changes. Packaging checks must not rebuild/update the consumer Skill. Report synthetic validation separately from any later separately authorized real-platform test.
