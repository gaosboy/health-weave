# unified-health-model · Development submission 01

## Candidate and sealing

Assigned checkout at `/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/.local/worktrees/unified-health-model/development`. Parent and actual worktree HEAD remain `1d03bfad143821de26ff9412f0edb29d18b82ba4`. Git refused to create `/Users/gaosboy/Projects/health-weave/.git/worktrees/development2/index.lock` with Operation not permitted. No real index or branch update succeeded. Main agent sealing is required.

I reviewed the 15 implementation, documentation and regression files through a temporary Git index and object directory. The isolated commit object is `932bf8f93b304a80a04d15c735881035445f5cbc`, tree `034330c83dde612d6ef9c1176ecd473b1441757d`. All source changes remain in the assigned checkout. The untracked evaluator directory was excluded. I reapplied the patch to a second index initialized at the parent and verified the identical tree and an empty tracked diff against the candidate.

- Complete binary-capable full-index patch at `/private/tmp/hwcheck.ItghTp/submission-01.patch`, SHA-256 `fe2aeb20ee4de7caeb189c96ca7e0e8fcd08d7f90780769171e0833743f6bfc7`.
- Raw commit object contents at `/private/tmp/hwcheck.ItghTp/submission-01.commit`, SHA-256 `80394047255ce05378bd192cfa418d00c1ea189f31c55d0ce4382bdd538a76eb`.

For the main agent with repository write access, from the assigned checkout with the baseline index and edits still present, the following reconstructs the object without moving any ref. Review and seal the branch separately. On a clean baseline use `git apply --index` in place of `git apply --cached`.

```sh
T=/private/tmp/hwcheck.ItghTp
git apply --cached "$T/submission-01.patch"
git diff --cached --check
git diff --cached --stat
git write-tree
git hash-object -w -t commit "$T/submission-01.commit"
git diff --exit-code 932bf8f93b304a80a04d15c735881035445f5cbc --
```

## Frozen inputs

All three documents are siblings of this submission. Digests checked before development and again before delivery.

| Input | Version | SHA-256 |
| --- | --- | --- |
| unit-spec.md | 3.1 | e5fbd8b0bf243d6305c7f2d2c28cce60a2cc4f40c3063d61fbaba83afd003acb |
| evaluation-contract-v1.md | 1 | 5caaf72ac8ae80a4336963a8497c0461b8067542e1a1402e2b49e637d37b0337 |
| evaluation-cases-v1.md | 1 | 369c1c38c1dc63105cf5520f558ffe7196ee37792bb9ef4967cc483a8e845103 |

Both executable SHA-256 checks in the cases document passed. No evaluator file was edited or staged.

## Binding and public interfaces

Use `core.language.health.entities` as `e`. Pass typed `e.Projection(key, entity_type, payload, start, end, reporting_date, field_states, lineage, native_source=..., sleep_id=...)` outputs to `core.language.integration.IntegrationResult(rule, rule_version, outputs, disposition='mapped', profile=())`. Integrate committed ChannelRevision objects as usual. A deleted disposition with empty outputs withdraws the source record. Model version 3 is on unified records and evidence. The core schema remains version 2 with additive tables.

- Caller-bound `ops.health.profile(account_id=...)` returns account_id, data_revision, profile and fields. CLI `profile --account` and the shared health.profile command expose it. Existing health.query, health.explain, integration.related, integration.reintegrate, integration.rebuild, sync.recover and data.purge_connection remain the entry points.
- Project BodyHeight(height_m) and BodyWeight(weight_kg) directly. For points provide start only. The Engine selects end when available. For other fields pass a tuple of `e.ProfileField(name, value, observed_at, e.PROFILE_UNITS[name], state='present', source_value=None)` via profile. A profile-only result can have empty outputs. Sex codes are male, female and other. Blood groups use ABO and +/- signs. Characteristic states explicit_null, unknown, unreadable and not_authorized use None. Read failures retain prior values with diagnostics. The latest-field-v1 rule stores candidates in profile_candidates and current per-owner rows in profile_fields. Conflicts expose evidence with a null effective value.
- Sleep('in_bed') or Sleep('reported', kind='nap', total_sleep_seconds=...) uses start/end. Set native_source on window and stage projections. SleepStageInterval(stage, source_stage, method, None, duration_seconds) uses absolute times. Set sleep_id on a stage or SleepAssessment projection for an explicit existing same-connection event ID. Unresolved explicit IDs are rejected, so integrate that parent first. Sleep inputs and parent_id are in sleep_inputs. Read payload.stage_ids, assessment_ids, stage_durations, gap_seconds, conflict_seconds and coverage. The sleep-union-v1 derivation and member evidence are under health.explain(...)[“sleep”]. A single association read exceeding 4096 fails atomically. A partial interval without positive evidence for a quantity returns None. Contradictory awake/asleep spans count toward neither observed value. Conflicting sleep subdivisions still count once as asleep.
- BloodPressure(120, 80, systolic, diastolic) takes two PressureMember(correlation_id, member_id, conversion, resource=None) values. Use the correlation upstream ID for the revision. Member resource defaults to that revision's resource. Standalone members use channel_only. integration.related returns pressure_members for both ends once the corresponding channel records exist. HeartRate.sample_group selects details over summaries within a revision. Use HeartRate.relations for workout links and WorkoutSession.active_duration_seconds for reported active time.
- Vital aggregation uses point (start only), mean, minimum or maximum (positive interval). BodyTemperature accepts site. EnergyExpenditure(kind, kcal) uses active or basal. ActivityDistance(meters) defaults to walking_or_running. ActivityRingSummary(move_mode, timezone, ...) uses energy or duration, IANA timezone, reporting_date and interval boundaries. Pass optional unknown, not_reported and explicit_null through projection field_states.

## Development checks

Shared `/Users/gaosboy/Projects/health-weave/.venv/bin/python` 3.15.2 with PYTHONPATH set to the checkout. Bootstrap import resolved inside it. All runtime data was temporary and synthetic. Commands follow the contract.

- Seven frozen direct tests passed. Both frozen sequences completed with the contract runpy command and this stdin binding.

```python
factory=runpy.run_path("tests/test_unified_health.py")["SyntheticChannel"]
```

- Seven development tests passed in tests/test_unified_health.py. SyntheticChannel supplies in-memory committed input heads and pending work, using the real Engine, SQLite, public queries and offline reintegration. Its restart reopens the core store and retains the synthetic channel double. Cases include receipt rollback and recovery, purge fallback, explicit links and ambiguity, DST, pressure reverse lookup, ring/vital semantics and 1001 stages with bounded failure and recovery. EXPLAIN QUERY PLAN selected sleep_parent and sleep_range.
- Full discovery ran 296 tests, 277 passed and 19 errored. A temporary git archive of the baseline ran 289 tests with the identical 19 error IDs. Local socket binds were denied for callback and raw transport tests. The environment prevented a clean full-suite run. No new error or failure IDs remained.
- pip check passed. The temporary demo returned steps 60, 70, 80 and mean 70. HTML and manifest were present and nonempty. The family CLI profile response matched ToolChain. Staged and candidate diff checks passed.

Independent acceptance remains with the evaluator. Native HealthKit parsing, HTTP, real authorization, old database migration and Oura mapping changes are outside this submission.
