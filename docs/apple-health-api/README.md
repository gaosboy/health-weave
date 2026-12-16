# Apple Health receiver

Health Weave accepts client-serialized HealthKit objects. HTTP API 1, page schema 1, private channel schema `apple-health-1` and integrator `apple-health-1.0` are versioned independently. The design uses the 2026-12-15 HealthKit references recorded for the service. See [sample types](https://developer.apple.com/documentation/healthkit/hksample), [anchored queries](https://developer.apple.com/documentation/healthkit/hkanchoredobjectquery), [quantity series](https://developer.apple.com/documentation/healthkit/hkquantityseriessamplequery), [sleep analysis](https://developer.apple.com/documentation/healthkit/hkcategoryvaluesleepanalysis) and [activity summaries](https://developer.apple.com/documentation/healthkit/hkactivitysummary).

## Start locally

With an existing active caller, a working system keyring and a new file path in a private directory outside the checkout, run

```sh
health-weave --actor CALLER_ID apple-health serve --token-file "$HOME/.health-weave/pairing" --port 8765
```

The server defaults to 127.0.0.1. HTTP is plaintext. Use `--host` with a specific RFC 1918 address only on an explicitly trusted LAN. Set `--namespace` consistently per Apple developer identity namespace (default `local`). Transfer the mode-0600 file privately to the client. Stop with Ctrl-C. The issuing server removes its file on normal exit and invalidates the random bearer. Concurrent listeners inside one process with the same runtime, actor, host and namespace recognize active sessions by their issuing token. Each session can select one Owner. An account and an Apple identity each have one active binding. The receiver trusts the paired client's report of the opaque Apple user ID. Keep identity tokens, authorization codes, HealthKit consent, local network permission and ATS configuration on the device.

For a complete synthetic run from the repository root, use `PYTHONPATH="$PWD" .venv/bin/python tests/apple_health_client.py`. The [client](../../tests/apple_health_client.py) launches the CLI on loopback port zero with a temporary runtime and in-memory key provider. It discovers accounts, pairs, sends and replays a page, finishes the stream, checks the public profile and verifies restart behavior. This Python client simulates iOS. No Apple connection or device authorization is needed.

## HTTP sequence

Use UTF-8 JSON under `/v1/apple-health` with one `Authorization: Bearer <private value>` header. Success returns `{"ok":true,"data":{}}`. Failure returns `{"ok":false,"error":{"code":"...","message":"...","retryable":false}}`.

| Request | Action and result |
| --- | --- |
| GET /accounts | Read active accounts and bound_account_id. Use an actual account_id, never self. |
| POST /account-bindings | Send `{"account_id":"<chosen ID>","apple_user_id":"<opaque user>" }`. Returns account_id, connection_id and bound status, 201 on creation or 200 on restore. |
| GET /capabilities | Inspect versions, checksum, limits, resource kinds and integrated type identifiers. |
| PUT /accounts/{account_id}/streams/{stream_id}/pages/{ordinal} | Start at zero with a fresh stream UUID. Send one page at a time. A 200 or 202 confirms collection. |
| GET /accounts/{account_id}/streams/{stream_id} | Inspect state (open, completed or abandoned), next_ordinal and integration_state. |
| POST /accounts/{account_id}/streams/{stream_id}/abandon | Discard unfinished parts, preserve complete revisions and return state. Idempotent for abandoned streams. |

For JSON bodies send one Content-Length and Content-Type application/json. No compression or transfer encoding. On every PUT set X-Body-MD5 to the lowercase hexadecimal MD5 of the exact bytes sent. Preserve the bytes for retries. After credentials, scope, size and checksum checks, the receiver encrypts the original bytes and acquisition context before parsing. Page replay compares SHA-256. A matching retry preserves page_id and collection counters and returns duplicate=true with current integration status. Send a fresh stream for a new scan. Only one stream can be open per connection.

```json
{
  "schema_version": 1,
  "resource": {"kind":"quantity","type_identifier":"HKQuantityTypeIdentifierStepCount"},
  "selection": {"kind":"time","start":"2026-01-01T00:00:00Z","end":"2026-01-02T00:00:00Z","timezone":"UTC","read_visibility":"unknown"},
  "terminal": true,
  "records": [{
    "operation":"upsert","uuid":"f507f00a-f190-4a62-b8e8-926b8102fe60",
    "start_date":"2026-01-01T00:00:00Z","end_date":"2026-01-01T00:10:00Z",
    "source_revision":{"source":{"bundle_identifier":"org.example.synthetic"}},
    "device":{"name":"Synthetic watch"},"metadata":{"optional":null},
    "data":{"quantity":{"value":120,"unit":"count"},"aggregation_style":"cumulative","count":1}
  }]
}
```

Keep resource and selection fixed. Time windows select sample starts in [start, end), allowing an end beyond the window. Include offset timestamps with seconds. Use an IANA timezone. For incremental sample changes use `{"kind":"anchor"}`. Keep query anchors by type and filter on the client, checkpoint collected pages and advance the durable anchor after the terminal receipt. Only explicit `{"operation":"delete","uuid":"<sample UUID>"}` removes a sample. After deletion, resending a sample UUID for the same Owner, connection and native resource preserves the tombstone. The server archives the bytes and issues a collection receipt with no new revision for that sample. Empty terminal pages complete visible enumeration. They make no claim of full read authorization. Include read_visibility and any earliest readable date in selection when known. Selection details remain encrypted.

Each request can carry 500 records and 8 MiB including JSON overhead. For a larger record replace records with `"record_part":{"index":0,"total":2,"sha256":"<whole record hex>","data":"<base64 chunk>"}`. Split one UTF-8 JSON record by bytes into at most 32 consecutive pieces totaling at most 64 MiB. Use the same lowercase SHA-256 in every piece. Only the final piece may close the stream. The receiver validates the reconstructed record before committing it.

Read page.collection (accepted_records, new_revisions, awaiting_parts) independently of page.integration (status, confirmed_revisions, pending_revisions, errors). A 202 indicates waiting_for_parts or pending. Poll the stream or replay a page. Retry 409 LEASE_BUSY and 503 dependency errors after recovery. Resolve other 409 stream or binding conflicts before continuing. Correct 400 framing, checksum or JSON, 413 size, 415 encoding or 422 structural errors at the same uncommitted ordinal. Check pairing for 401, scope for 403 and route or stream for 404.

## Native examples

Use the common record and page above, changing kind, type_identifier, data and timestamps together. All examples are synthetic. Unknown extensions, enum values, ordered arrays, nulls and typed metadata remain in channel revisions.

| Kind and native type | Example data or rule |
| --- | --- |
| quantity, HKQuantityTypeIdentifierHeartRate | `{"quantity":{"value":70,"unit":"count/min"},"count":2,"series":[{"start_date":"2026-01-01T00:01:00Z","quantity":{"value":60,"unit":"count/min"}},{"start_date":"2026-01-01T00:02:00Z","quantity":{"value":80,"unit":"count/min"}}]}`. Details take precedence. With no series, equal endpoints mean a point. A positive interval with statistic mean, minimum, maximum or median is a window summary. Omit statistic for a constant interval. |
| quantity, same prefix | RestingHeartRate and WalkingHeartRateAverage use count/min. HeartRateVariabilitySDNN uses ms. OxygenSaturation uses % in [0,1], RespiratoryRate count/min and BodyTemperature degC. For these three vitals use a point or explicit interval statistic mean, minimum or maximum. Use a distinct native identifier for temperature deviations. ActiveEnergyBurned and BasalEnergyBurned use kcal, DistanceWalkingRunning uses m. Keep each device's StepCount interval separate. Overlaps cannot establish a daily total. |
| quantity, measurements | Height and WaistCircumference use m or cm, BodyMass and LeanBodyMass kg, BodyMassIndex count, BodyFatPercentage % in [0,1]. Sample end determines profile recency. |
| characteristic, HKCharacteristicTypeIdentifierDateOfBirth | Use selection `{"kind":"snapshot"}` and record `{"operation":"upsert","observed_at":"2026-01-01T00:00:00Z","data":{"value":{"year":1990,"month":2,"day":1}}}`. Same prefix for BiologicalSex (1 female, 2 male, 3 other) and BloodType (1 through 8 for A+, A-, B+, B-, AB+, AB-, O+, O-). Use data `{"value":null}`, `{"state":"unknown"}` or `{"state":"unreadable"}`. The type identifies the snapshot. |
| category, HKCategoryTypeIdentifierSleepAnalysis | `{"value":0}` creates an in-bed event. Use 1 asleep unspecified, 2 awake, 3 core, 4 deep or 5 REM. Optional data.in_bed_uuid explicitly names a previously received window. Otherwise only a unique containing window with matching bundle and device can acquire a stage. HKCategoryTypeIdentifierMindfulSession uses `{"value":0}` and a positive interval. |
| correlation, HKCorrelationTypeIdentifierBloodPressure | `{"members":[{"type_identifier":"HKQuantityTypeIdentifierBloodPressureSystolic","uuid":"00000000-0000-4000-8000-000000000001","quantity":{"value":120,"unit":"mmHg"}},{"type_identifier":"HKQuantityTypeIdentifierBloodPressureDiastolic","uuid":"00000000-0000-4000-8000-000000000002","quantity":{"value":80,"unit":"mmHg"}}]}`. Members can instead carry sample.data.quantity. Standalone quantities and incomplete pairs stay in Link. |
| workout, HKWorkoutTypeIdentifier | `{"activity_type":37,"active_duration":{"value":480,"unit":"s"},"events":[{"type":"pause"}],"energy":{"value":42,"unit":"kcal"},"distance":{"value":900,"unit":"m"}}`. Omitted totals remain absent. |
| activity_summary, HKActivitySummary | Selection `{"kind":"report_day","start":"2026-01-01","end":"2026-01-02","timezone":"UTC"}`. Replace UUID with report_day "2026-01-01" and timezone "UTC" on the record. Use local midnight boundaries. Data `{"move_mode":"energy","move_energy":{"value":90,"unit":"kcal"},"move_energy_goal":{"value":300,"unit":"kcal"},"exercise_duration":{"value":5,"unit":"min"},"exercise_duration_goal":{"value":30,"unit":"min"},"stand":{"value":2,"unit":"count"},"stand_goal":{"value":12,"unit":"count"}}`. For duration mode replace Move fields with `"move_mode":"duration","move_duration":{"value":5,"unit":"min"},"move_duration_goal":{"value":20,"unit":"min"}`. |

The following records use the same sample envelope and remain channel-only.

| Kind and example identifier | Example data |
| --- | --- |
| workout_route HKWorkoutRoute | `{"workout_uuid":"00000000-0000-4000-8000-000000000003","locations":[{"latitude":0,"longitude":0}]}` |
| heartbeat_series HKHeartbeatSeries | `{"beats":[{"seconds":0.5,"gap":false}]}` |
| electrocardiogram HKElectrocardiogram | `{"lead":"I","voltages":[{"seconds":0,"value":0,"unit":"mV"}]}` |
| audiogram HKAudiogramSample | `{"points":[{"hz":250,"left_db":0,"right_db":null}]}` |
| clinical HKClinicalTypeIdentifierLabResultRecord | `{"display_name":"Synthetic","fhir":{"version":"4.0","resourceType":"Observation","id":"sample"}}`. Times indicate download only. |
| attachment HKAttachment | `{"parent_uuid":"00000000-0000-4000-8000-000000000003","size":1,"content_type":"application/octet-stream","bytes":{"encoding":"base64","data":"AA=="}}` |
| correlation HKCorrelationTypeIdentifierFood | `{"members":[{"uuid":"00000000-0000-4000-8000-000000000004","type_identifier":"HKQuantityTypeIdentifierDietaryProtein"}]}` |
| category HKCategoryTypeIdentifierFuture | `{"value":99}` |
| sample HKFuture | `{"class":"HKFuture","items":[null,0,false]}` |

## Offline operations

Use caller-bound ToolChain operations with the explicit account_id. Run `ops.sync.recover(account_id=owner)` after interruption, then inspect `ops.health.query(entity='all', account_id=owner).coverage`. Each completed stream reports a separate interval and integration status. Anchor and snapshot completions have no historical interval. Use `ops.integration.reintegrate(account_id=owner, connection_id=connection)` to reapply current heads after an integrator upgrade. Read `health.profile`, `health.explain` and `integration.related` for current fields and evidence. Pull sync lists push_only connections separately. Restore lost keys before retrying. Health purge removes channel data and suppresses the binding while retaining private pairing state and keys.
