# Source integration

[中文](source-integration-zh.md) · [Entry](../../AGENTS.md)

Read for Link, channel integrators, authorization, sync, or platform specification changes. The [channel development case](oura-integration-case.md) illustrates these rules in an existing implementation.

## Platform evidence and responsibilities

Read the relevant local specification and verify official documentation before implementing a Link. Record the spec snapshot, API version, channel schema, and integrator version. Verify supported resources, permissions, response semantics, and limits independently for each source. When updating specifications, preserve the original artifact and validate JSON, references, and available OpenAPI semantics.

Only Link manages platform identity, credentials, raw protocols, collection, archives, and private channel models. Define a source-specific resource registry and stable record identities. Preserve complete returned objects, including nested data, explicit null, missing fields, zero, unknown fields or enums, and undecoded data. When identity is unusable or records with the same natural key conflict, retain the evidence and fail the page. Keep fields without a unified interpretation in the channel model.

## Collection, persistence, and recovery

- Collect by resource → bounded window slice → page, with one request in flight. Preserve filters across cursor requests and validate empty pages, termination, and repeated or cyclic cursors. Bound request time, response size, retries, splitting, and integration work. Store page bookkeeping and pending work on disk.
- Before parsing, write encrypted original response bytes and acquisition context. Then commit the complete channel revisions, page receipts, and pending work atomically. Integrators read only committed channel revisions.
- Scope connections, revisions, receipts, associations, and queries to the owner. Use per-connection leases for synchronization, keep HTTP and backoff outside the write lock, and recheck owner and connection state under the commit guard. Acquisition order guards against late local revisions. Use documented upstream revision semantics when they are available.
- Track contiguous collection and integration coverage independently by owner, connection, resource, window kind, and timezone. Verify terminal page chains before advancing collection. Advance integration coverage after the corresponding work is acknowledged. Snapshots have no historical coverage.
- Preserve committed channel data and pending work on integration failure. Recover orphan archives and complete page chains offline, then process pending revisions using core receipts. Require explicit source deletion evidence. An empty response alone leaves existing records intact.

See [runtime data](runtime-data.md) for transaction, recovery, and cleanup rules.

## Channel integrator rules

1. Register exactly one integrator per enabled channel in `core/adapters/plugins.py`. Engine invokes its standard entry point with one committed `ChannelRevision` and a read-only `IntegrationContext`. The entry point dispatches by resource or record type to domain rules that return a typed `IntegrationResult`.
2. One channel record may produce one or several unified records. Every unified record has exactly one channel record as its source. Distinct source records stay separate even when event time or origin matches. Explicit channel-only or deleted records can yield no output.
3. Use stable child keys for the complete output set. Engine stores the indexed association from the stable channel record ID and child key to the unified record ID. Reuse the unified ID and replace content for the same key. Withdraw vanished children and reuse their IDs if they return. Skip an already processed revision of the same integrator version. Older revisions cannot overwrite newer results.
4. Use the context to look up associations by either ID within the current owner and connection. The public `integration.related` operation uses owner scope and paginates results. Engine commits unified records, associations, source heads, and receipts in one core transaction before acknowledging channel work.
5. Record source evidence, field states, unit conversions, and integrator and rule versions. Advance the integrator version when output rules change. Use `integration.reintegrate` to apply the new version to committed current channel records offline.

## Authorization boundary

Use the optional `AuthorizationAdapter` for authorization. Keep reusable application credentials, per-account grants, and sessions in private protected storage. The trusted local UI calls public authorization operations. Agents must not collect secrets or code-bearing callback URLs. Keep credential operations out of generic JSON dispatch.

Bind authorization to the owner and a verified source identity. Use the verification mechanisms required by the protocol and keep the authorization server and exchange configuration fixed to the session. Distinguish requested permissions, actual or unknown grants, and resource access failures. Use safe error codes and follow the source's refresh and rotation rules, including recoverable handling of uncertain outcomes. Health data purge does not by itself revoke grants.

Use synthetic platform doubles and temporary stores. Obtain separate authorization for live authorization, synchronization, or diagnostics that contact an external service.
