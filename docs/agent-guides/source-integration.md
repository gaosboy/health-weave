# Source integration

[中文](source-integration-zh.md) · [Entry](../../AGENTS.md)

Read for Link/Merge, OAuth, mapping, sync, or platform specification changes.

## Platform evidence

Before implementing a Link, read the local specification and check the official documentation. Record snapshot, API, and mapper versions and differences; do not infer support from a target design or the mere presence of an endpoint.

| Source | Local references | Official reference | Current scope |
| --- | --- | --- | --- |
| Oura | [Snapshot notes](../oura-api/README.md), [OpenAPI](../oura-api/openapi.json), [binding/schema](../oura-api/binding.md) | [v2 docs](https://cloud.ouraring.com/v2/docs) | OAuth binding only; no health mapper/sync |
| WHOOP | [Snapshot notes](../whoop-api/README.md), [OpenAPI](../whoop-api/openapi.json) | [API docs](https://developer.whoop.com/api/) | Not implemented; partner endpoints do not imply ordinary OAuth access |

Preserve original specifications. When changing them, validate JSON, references, and available OpenAPI semantics without unrelated whole-file formatting. JSON parsing alone is not full OpenAPI validation; WHOOP's known omissions are in its snapshot notes.

## Ingestion and integration invariants

Only Link manages platform accounts, credentials, raw protocol, collection, archives, and mapping. Archive raw response bytes reliably before returning mapped candidates or committing live data. Merge consumes unified candidates and returns proposals; it does not call Link, access credentials, or write storage directly.

Scope every connection, batch, source head, candidate group, and commit to its owner. Preserve evidence hashes, source revisions, mapper/Merge/policy versions, unit transformations, field lineage, and selection reasons. Model authorization gaps, no data, unscored values, and missing fields separately.

Account for pagination, updates, deletion evidence, duplicates, partial failures, retries, and recovery. Empty responses do not imply deletion. Do not let late old revisions replace newer values or tombstones. Same revision with different content is a conflict. Merge against committed source heads plus batch changes, not just the latest page. Preserve stable entity IDs through source selection and policy rebuilds.

Archive/mapping/commit failures must not advance effective source heads. Keep recoverable evidence and idempotent receipts; independent batches should remain recoverable. See [runtime data](runtime-data.md) when changing transactions or recovery.

## Oura authorization boundary

Oura credentials, sessions, tokens, and platform IDs remain in Link's independent authorization store. Engine invokes the optional AuthorizationAdapter through public authorization operations. User interaction belongs in the local terminal; agents must not collect secrets or code-bearing callback URLs. Credentials are not exposed through generic JSON dispatch.

Preserve per-Account grants, owner/connection identity, session-specific server and wire scope, state/PKCE/issuer checks, and safe error classification. Binding and recovery details are in [binding/schema](../oura-api/binding.md); snapshot notes document modern/legacy differences. Do not silently add health synchronization, refresh, revocation, or secret rotation: these are not current capabilities. Health purge does not revoke authorization.

Real authorization and sync need separate user authorization. The client-authentication diagnostic also requires explicit authorization; it uses synthetic invalid codes and must not automatically run during normal binding. Verify with platform doubles and temporary stores, never real credentials in fixtures or logs.
