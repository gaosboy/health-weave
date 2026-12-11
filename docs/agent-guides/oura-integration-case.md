# Oura integration case: binding and synchronization

[中文](oura-integration-case-zh.md) · [Source integration rules](source-integration.md) · [AGENTS entry](../../AGENTS.md)

Use the completed Oura binding/sync implementation as a development checklist for another connector. This case covers reusable work items and acceptance criteria; platform-specific protocols, fields and compatibility issues belong in the platform references. Check [runtime capabilities](../oura-api/runtime.md) before assuming a feature is supported.

## Binding and authorization

| Development item | Points to check |
| --- | --- |
| Responsibilities and public contracts | Reuse the existing Account, Connection and optional authorization interfaces. Applications call ToolChain; Engine coordinates; Link owns platform identity, credentials and protocols. Keep platform details out of application/business logic. |
| Account and source identity | Define how a verified platform identity or source context belongs to an Account. Separate caller (`actor_account_id`) and owner (`account_id`); selecting an owner does not switch the caller. Specify default-account and reauthorization behavior. |
| Application configuration and credentials | Separate reusable application configuration from per-Account grants. Keep credentials encrypted in private storage with system-keyring keys; a missing key must not silently replace an existing one. Accept secrets through a trusted local input path and expose only safe status metadata. |
| Authorization session and identity verification | Persist the session, participants, expiry and protocol-required verification material. Validate callbacks and identity before committing the connection; handle duplicate callbacks, cancellation, expiry and interrupted saves. Display success only after the complete binding operation commits. |
| Permission and token lifecycle | Declare required capabilities and distinguish requested permissions from actual grants. Binding does not imply access to every resource. Implement supported expiry/refresh/reauthorization flows, respect token rotation and operation idempotency, and make uncertain outcomes recoverable or explicitly require reauthorization. |

Implementation entry points: [authorization contracts](../../core/language/interfaces.py), [Oura Link](../../core/adapters/link/oura/__init__.py), [binding CLI](../../core/applications/cli/oura.py). These illustrate responsibilities; derive each new platform's protocol from its own specification.

## Synchronization and storage

| Development item | Points to check |
| --- | --- |
| Channel and unified models | Give each source a private channel model that preserves complete returned objects, nested/unknown fields and missing/null/zero distinctions. Keep the unified model source-independent, with explicit measurement methods, units, times and relationships. Document fields retained only in the channel model. |
| Resource registry and sync planning | Register resource capabilities and date/time/snapshot selection. Implement explicit window/item selection first, then range/full/incremental wrappers. Define endpoint inclusion, timezone, latest cutoff, baselines and overlap; snapshots do not provide historical coverage. |
| Serial pagination and resource budgets | Process resource → bounded slice → page with one request in flight and no prefetch. Preserve selection filters, verify terminal/cyclic cursors, respect rate limits and bound request duration, response size, retries, splitting and mapping work. Keep backlog bookkeeping on disk. |
| Evidence and channel persistence | Archive encrypted exact response bytes and acquisition context before business parsing. Atomically commit complete channel revisions, page receipts and mapping outbox. Use stable source identity and evidence hashes for idempotency and updates; do not infer deletion from an empty response. |
| Channel integrator | Register a standard entry point that dispatches each committed revision to its domain rule. Validate typed output and preserve conversions and lineage. Use framework associations to replace children by stable keys and trace records in both directions. |
| Transactions, progress and recovery | Commit unified projections/data/receipts before acknowledging channel work; do not assume cross-database atomicity. Track contiguous collection and integration independently. Use receipts for offline replay and interrupted-commit recovery. Use connection leases and short write locks; never hold write locks across HTTP/backoff. |
| Query, CLI and observability | Expose scoped operations through ToolChain. Show per-request window/page/attempt/status/count/size/time metadata and a resource summary, with separate collection/integration results. Retain structured output for scripts, meaningful exits and plain text when color is unavailable. Ordinary display/observer failures must not change synchronization. |

Implementation entry points: [resource collector](../../core/adapters/link/oura/collection.py), [channel models](../../core/adapters/link/oura/channel_models.py), [channel store](../../core/adapters/link/oura/channel_store.py), [channel integrator](../../core/adapters/integration/oura/__init__.py), [Engine orchestration](../../core/engine/channel_sync.py), [association and commit](../../core/engine/channel_integration.py), [public operations](../../core/toolchain/operations.py). The [mapping inventory](../oura-api/mapping.md) illustrates field-coverage documentation.

## Verification and delivery

- **Test the complete workflow:** use synthetic platform responses, temporary stores and key doubles for authorization, owner isolation, pagination/retries, updates, mapping failures, interrupted commits, recovery and CLI behavior. Separately authorize real-platform checks; test counts alone do not prove integration correctness.
- **Accept each data stage separately:** verify selected windows and terminal page chains; compare API responses, archived evidence and unique channel objects for loss or modification; then validate unified semantics and lineage. Distinguish received records, unique source objects, revisions and unified entities. Successful requests/checkpoints alone do not prove complete data coverage.
- **Provide repeatable maintenance and packaging:** separate channel data, unified data, credentials and output cleanup, with scope previews and dependency checks. When retaining channel data to rebuild derived data, reset acknowledgments so replay remains possible. See the [reset example](../../tests/README.md#reset-a-disposable-local-test-runtime). Validate an installed wheel outside the source tree and maintain usage/runtime documentation. Do not describe local cleanup as remote revocation or complete physical erasure.

Keep credentials, private configuration and real health records out of documentation, fixtures, ordinary logs and packages. Reuse the engineering boundaries and verification method; determine each connector's platform behavior independently.
