# Architecture and contracts

[中文](architecture-zh.md) · [Entry](../../AGENTS.md)

Read for changes to layers, public types, account semantics, or component assembly.

## Responsibilities

- `core/language/`: executable Python models, interfaces, units, and validation. Configuration holds ordinary typed parameters, not a custom rule language.
- `core/engine/`: accounts, connections, sync, integration, queries, transactions, and recovery. Calls injected Links and channel integrators; does not manage global plugins or execute analyzers. `channel_sync.py` owns channel collection, projection integration, and recovery; the synthetic pipeline remains in `sync.py`.
- `core/adapters/`: source and integration implementations. Each Link owns platform accounts, credentials, raw protocol, complete typed channel models and private persistence. Each channel integrator dispatches a committed revision to its domain rules. Adapters assemble their own extensions.
- `core/toolchain/`: public operations through which application health reads and writes enter Engine.
- `core/applications/`: CLI, API, Skill, analyzers, and reports. Applications assemble and execute analysis components.
- `core/infrastructure/`: shared technical I/O, encryption, and key stores. Do not create placeholder subsystems.
- `core/bootstrap.py`: `bootstrap()` performs dependency assembly only. It does not create accounts or discover plugins.

Adapters and applications explicitly assemble their own extensions in their respective `plugins.py`. Components declare `contract_version="1"` and a component version; assembly validates interfaces and identities. Engine receives assembled instances and does not discover, install, or load plugins. Components are trusted Python objects, not sandboxed code.

## Identity and health contracts

`Account` is the only account model. Owner and caller are roles of the same entity: `account_id` owns data; `actor_account_id` initiates an operation. `self` resolves to the caller even when maintaining another family member's data. Connections, tasks, queries, integration, replay, caches, and deletion must retain owner scope. Platform accounts remain private to Link.

There are two persistent model families: Link-private channel models preserve complete platform structures and revisions; Language defines unified health/device entities and the committed `ChannelRevision` contract. Applications read unified data through ToolChain and do not expose channel payloads as a second public health API or read storage directly. Preserve field provenance, unit conversions, measurement methods, and selection reasons. Distinguish missing fields, explicit null, zero, pending/unscored values, insufficient authorization, and no data. Do not treat similarly named measurements or platform scores as interchangeable.

Oura uses archive → channel transaction/outbox → channel integrator → unified records/associations/receipt transaction → outbox acknowledgment. Complete channel persistence precedes mapping, including fields without a unified interpretation. Collection and integration have independent contiguous progress by resource/window kind/timezone. Process resources, slices, pages and bounded mapping chunks serially; keep backlogs on disk.

The unified types include profiles, sleep, workouts, daily activity, assessments, measurements, relationships, signals, and devices. WHOOP and Apple Health inform method/cycle/category/origin semantics and synthetic model tests; their connectors are not implemented. A unified record has exactly one channel record as its source. Stable source and child keys determine replacement and withdrawal.

The new model has no compatibility requirement with the old two-metric Observation model, legacy health state, or `fetch()/normalize()` path. Preserve Accounts, caller/default selection, Oura bindings and credentials; unsupported old health state must fail explicitly without automatic reset. The existing synthetic resting-heart-rate demo/analyzer remains a separate supported pipeline.

## Focused references and checks

- Read [architecture](../design/architecture.md) for responsibility and compatibility changes; read [health model](../design/health-model.md) for entity, field, time, or unit changes.
- Consult [runtime capabilities](../design/runtime.md) before claiming a target contract is implemented.
- Update the [glossary](../glossary.md) for renamed layers, components, or core entities.
- Select boundary, Language, and component tests using the [test index](../../tests/README.md). For sync or application behavior, also read the relevant task guide.
