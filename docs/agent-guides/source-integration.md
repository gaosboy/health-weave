# Source integration

[中文](source-integration-zh.md) · [Entry](../../AGENTS.md)

Read for Link, channel integrators, OAuth, sync, or platform specification changes.

For a concise development example, see the [Oura binding and synchronization case](oura-integration-case.md): reusable work items, engineering boundaries and acceptance checks for the next connector. This guide defines the shared rules; the case does not replace current runtime limits.

## Platform evidence

Before implementing a Link, read the local specification and check the official documentation. Record snapshot, API, and mapper versions and differences; do not infer support from a target design or the mere presence of an endpoint.

| Source | Local references | Official reference | Current scope |
| --- | --- | --- | --- |
| Oura | [Snapshot notes](../oura-api/README.md), [OpenAPI](../oura-api/openapi.json), [binding/schema](../oura-api/binding.md) | [v2 docs](https://cloud.ouraring.com/v2/docs) | OAuth/refresh, complete 19-resource channel collection, committed-revision mapping and unified integration; synthetic verification, real operations require authorization |
| WHOOP | [Snapshot notes](../whoop-api/README.md), [OpenAPI](../whoop-api/openapi.json) | [API docs](https://developer.whoop.com/api/) | Connector not implemented; model design input only; partner endpoints do not imply ordinary OAuth access |

Apple Health also informs the unified model (HealthKit methods, categories, correlations and producer identity); no Apple connector is implemented.

Preserve original specifications. When changing them, validate JSON, references, and available OpenAPI semantics without unrelated whole-file formatting. JSON parsing alone is not full OpenAPI validation; WHOOP's known omissions are in its snapshot notes.

## Ingestion and integration invariants

Only Link manages platform accounts, credentials, raw protocol, collection, archives, and the private typed channel model and store. Persist encrypted exact response bytes and context before business parsing, then atomically commit complete channel revisions, page receipts and integration outbox. Integration reads committed channel revisions. Engine commits unified data and processing receipts before acknowledging the outbox.

Preserve all 19 Oura resources, including nested fields, explicit null/absent/zero, unknown additive fields/enums, metadata and undecoded signals. Validate known shapes; unusable identity or conflicting natural-key samples fail the page while retaining evidence. Channel-only fields stay private rather than leaking arbitrary platform JSON into unified entities.

Scope every connection, batch, source head, association, and commit to its owner. Preserve evidence hashes, source revisions, integration component versions, unit transformations, and field lineage. Model authorization gaps, no data, unscored values, and missing fields separately.

Account for pagination, updates, deletion evidence, duplicates, partial failures, retries, and recovery. Require explicit evidence for source deletion. Do not let late old revisions replace newer values or tombstones. Same revision with different content is a conflict. Preserve stable entity IDs across updates to the same source record.

Archive/channel failure cannot advance collection. Integration failure retains committed channel data and pending outbox. Maintain separate contiguous `collected_through` and `integrated_through` per owner/connection/resource/window kind/timezone. Advance integration coverage only after the corresponding work is acknowledged. Snapshots have no historical coverage. Recover orphan archives/pages and verified terminal slice chains offline, then drain outbox using core receipts.

Use registry resource → bounded slice → cursor page order with one in-flight page and no prefetch. Preserve filters on every cursor request, validate terminal/empty/repeated/cyclic tokens, enforce request/byte/retry/split budgets, and bound mapping chunks. Store cursor fingerprints/page bookkeeping and integration backlog on disk. A per-connection lease prevents overlapping runs; never hold the runtime write lock across HTTP/backoff. Allocate acquisition ordering before the request and recheck active connection/owner under the commit guard. Acquisition ordering is not an upstream revision and cannot detect stale data returned by a new request. See [runtime data](runtime-data.md) when changing transactions or recovery.

## Channel integrator rules

Apply these rules when upgrading the framework and implementing channel integrators. The current Oura runtime still uses the Link mapper and `EntityMerge`. See the [detailed design](../superpowers/specs/2026-12-11-channel-integrators-design.md) and [implemented capabilities](../design/runtime.md).

1. Register one integrator per channel. Engine calls its standard entry point with one committed channel revision. The entry point dispatches by resource or record type to domain rules, such as sleep and workout. Rules return typed results. Framework code owns persistence and transaction handling.
2. A single channel record can produce one or several unified records. Each unified record has exactly one channel record as its source. Keep distinct source records separate, including those with the same event time or origin. Explicit channel-only data or deletion may produce no unified records.
3. Persist an indexed association from the stable channel record ID and child key to the unified record ID. Keep the logical channel record ID distinct from the revision ID. On update, reuse the unified ID for the same child key and replace its contents with the new output. Withdraw children missing from the new complete result. Skip duplicate revisions already processed with the same integrator version.
4. The framework provides read-only association lookups by channel record ID or unified record ID. Scope lookups to the owner, and to the current connection for rules. Bound and paginate results. Commit unified records, associations, and processing receipts in one core transaction before acknowledging channel work.

## Oura authorization boundary

Oura credentials, sessions, tokens, and platform IDs remain in Link's independent authorization store. Engine invokes the optional AuthorizationAdapter through public authorization operations. User interaction belongs in the local terminal; agents must not collect secrets or code-bearing callback URLs. Credentials are not exposed through generic JSON dispatch.

Preserve per-Account grants, owner/connection identity, session-specific server and wire scope, state/PKCE/issuer checks, and safe error classification. Binding and recovery details are in [binding/schema](../oura-api/binding.md); snapshot notes document modern/legacy differences. Health synchronization uses selected resources; authorization never sends a scope parameter and lets the user choose on Oura’s consent page. Bind has no resource/scope selector; sync `items` only filters acquisition. Keep the personal-identity verification requirement without injecting that scope into the authorization request. Record an omitted requested scope separately from actual grants; old grants do not expand automatically. New bindings default to Cloud (`legacy`), including saved applications; modern requires an explicit selection. Cloud can redirect into the modern authorization server; validate optional callback issuers against its fixed exact allowlist (modern Oura issuer and historical Cloud value), while explicit modern accepts only its own issuer. Use the same policy in the listener and Link, retain state/PKCE checks, and never derive token endpoints from callback input. Preserve unknown grants as unknown. Verify identity and resource access through actual API responses rather than rejecting solely from token scope metadata; retain safe errors for real endpoint denials. Refresh records a durable single-use attempt before network access, uses the binding’s server pair, atomically saves rotation, and requires reauthorization after an ambiguous outcome. Revocation and shared Secret rotation are not implemented; health purge does not revoke authorization.

Real authorization and sync need separate user authorization. The client-authentication diagnostic also requires explicit authorization; it uses synthetic invalid codes and must not automatically run during normal binding. Verify with platform doubles and temporary stores, never real credentials in fixtures or logs.
