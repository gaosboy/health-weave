# Architecture and contracts

[中文](architecture-zh.md) · [Entry](../../AGENTS.md)

Read for changes to layers, public types, account semantics, or component assembly.

## Responsibilities

- `core/language/`: executable Python models, interfaces, units, and validation. Configuration holds ordinary typed parameters, not a custom rule language.
- `core/engine/`: accounts, connections, sync, integration, queries, transactions, and recovery. Calls injected Link/Merge components; does not manage global plugins or execute analyzers. Keep `service.py` and `sync.py` until actual implementation needs justify splitting them.
- `core/adapters/`: source and merge implementations. Each source owns its platform accounts, credentials, and raw protocol; adapters assemble their own extensions.
- `core/toolchain/`: public operations through which application health reads and writes enter Engine.
- `core/applications/`: CLI, API, Skill, analyzers, and reports. Applications assemble and execute analysis components.
- `core/infrastructure/`: shared technical I/O, encryption, and key stores. Do not create placeholder subsystems.
- `core/bootstrap.py`: `bootstrap()` performs dependency assembly only. It does not create accounts or discover plugins.

Adapters and applications explicitly assemble their own extensions in their respective `plugins.py`. Components declare `contract_version="1"` and a component version; assembly validates interfaces and identities. Engine receives assembled instances and does not discover, install, or load plugins. Components are trusted Python objects, not sandboxed code.

## Identity and health contracts

`Account` is the only account model. Owner and caller are roles of the same entity: `account_id` owns data; `actor_account_id` initiates an operation. `self` resolves to the caller even when maintaining another family member's data. Connections, tasks, queries, integration, replay, caches, and deletion must retain owner scope. Platform accounts remain private to Link.

Language defines the public health model; applications must not create a second platform-shaped health model or read storage tables directly. Preserve field provenance, unit conversions, measurement methods, and selection reasons. Distinguish missing fields, explicit null, zero, pending/unscored values, insufficient authorization, and no data. Do not treat similarly named measurements or platform scores as interchangeable.

Only scalar Observation types for resting heart rate and steps currently exist; the demo and analyzer use resting heart rate. Sleep, workouts, scores, and HealthProfile in the target model are not implemented.

## Focused references and checks

- Read [architecture](../design/architecture.md) for responsibility and compatibility changes; read [health model](../design/health-model.md) for entity, field, time, or unit changes.
- Consult [runtime capabilities](../design/runtime.md) before claiming a target contract is implemented.
- Update the [glossary](../glossary.md) for renamed layers, components, or core entities.
- Select boundary, Language, and component tests using the [test index](../../tests/README.md). For sync or application behavior, also read the relevant task guide.
