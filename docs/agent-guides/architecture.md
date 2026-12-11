# Architecture and contracts

[中文](architecture-zh.md) · [Entry](../../AGENTS.md)

Read for layer boundaries, source layout, public types, account semantics, or component assembly.

## Source structure

| Path | Responsibility |
| --- | --- |
| `core/language/` | Executable models, units, validation, and component contracts. `channel.py` defines committed source revisions. `integration.py` defines the integrator entry point, result, and lookup context. `health/` defines unified entities. |
| `core/engine/` | Accounts, connections, synchronization, queries, transactions, and recovery. `channel_sync.py` plans collection and orchestrates pending work, recovery, and offline reintegration. `channel_integration.py` owns association lookup and atomic updates. `storage/` defines the core database. `sync.py` also serves the independent synthetic Observation pipeline. |
| `core/adapters/` | `link/` owns platform authorization, protocols, encrypted evidence and private channel storage. `integration/` contains one integrator per channel, with a standard entry point and domain rules. `merge/` serves the synthetic Observation pipeline. |
| `core/toolchain/operations.py` | Caller-bound public operations for authorization, sync and recovery, unified health/device queries, integration, and data maintenance. |
| `core/applications/` | `cli/`, `api/`, and `skill/` adapt requests to public operations. `commands.py` provides shared dispatch. `analyzers/`, `reports/`, and `common/output.py` handle analysis, rendering, and publication. |
| `core/infrastructure/` | Shared I/O, encryption, key stores, file locking, callback handling, and output paths. |
| `core/bootstrap.py` and `core/config.py` | Dependency assembly and runtime paths. Account initialization is an explicit public operation. |

Adapters and applications assemble their extensions in their respective `plugins.py`. Use trusted Python components with declared interface and component versions. Assembly validates required methods, identities, and the registration of exactly one integrator for each enabled channel model. Engine runs the supplied dependencies. Applications run analyzers and renderers.

## Identity and integration

`Account` is the only account model. `account_id` identifies the data owner, and `actor_account_id` identifies the caller. `self` resolves to the caller. Keep connections, jobs, data, queries, caches, and cleanup scoped to the target owner.

Link persists complete channel data. Language defines the independent unified health and device model. Applications access unified records via ToolChain. Preserve source evidence, field states, measurement semantics, units, and conversion rules.

The channel sequence is archive → channel revisions and pending work → integrator → unified records, associations and receipt → acknowledge pending work. The framework maps a single committed channel record to its own typed outputs, each with one source. Stable record and child keys determine replacement and withdrawal. Collection and integration coverage are tracked separately.

Version interface and schema changes explicitly. Unsupported persisted health schemas must fail with a clear error. Keep account, connection, and authorization state intact during an explicit health-data reset.

## Focused references

- [Architecture design](../design/architecture.md) and [health model](../design/health-model.md) define the wider contracts and entity semantics.
- [Source integration](source-integration.md) defines rule dispatch, identity, persistence, and recovery requirements.
- Check [runtime capabilities](../design/runtime.md) against claims about implemented features. Update the [glossary](../glossary.md) when renaming layers, components, or entities.
