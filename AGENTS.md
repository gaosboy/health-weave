# Repository Guidelines

[中文](AGENTS-zh.md)

## Purpose and current capabilities

Health Weave is a local, multi-source health system for agents and families. Each `Account` can own connections and unified health data and initiate operations. The runnable pipeline in `core/` uses synthetic sources for encrypted archives, Observation integration, queries, analysis, and HTML reports. Oura OAuth binding is implemented; Oura health synchronization and WHOOP integration are not implemented.

Read the [architecture](docs/design/architecture.md), [health model](docs/design/health-model.md), [runtime capabilities](docs/design/runtime.md), and [glossary](docs/glossary.md). Target designs do not imply implemented capabilities. Update the glossary when renaming layers, extension components, or core entities.

`Account` is the only system account model. `account_id` identifies the data owner; `actor_account_id` identifies the caller. Both refer to the same account type. Family members may maintain each other's data. `self` always means the caller; selecting another owner does not switch identity.

## Implementation boundaries

- `core/language/`: executable Python models, interfaces, units, and validation. Configuration holds ordinary parameters, not a custom rule language.
- `core/engine/`: accounts, connections, sync, integration, queries, transactions, and recovery. Calls injected Link/Merge components; does not manage global plugins or run analyzers. Keep `service.py` and `sync.py` until implementation needs justify splitting them.
- `core/adapters/`: source and merge adapters. Each source owns its platform accounts, credentials, and raw protocol; adapters assemble their own extensions.
- `core/toolchain/`: public operations. Application health reads and writes enter Engine through this layer.
- `core/applications/`: CLI, API, Skill, analyzers, and reports. Applications assemble and execute analysis components.
- `core/infrastructure/`: shared technical I/O, encryption, and key stores. Do not create placeholder subsystems.
- `resources/`: project-wide static resources, including templates, offline guides, styles, and images. Keep shared assets at this repository root, rather than under an application. Package required consumer assets as `core.resources`; generated files belong in runtime output. Never store credentials, runtime configuration, databases, or private data here.

Each side assembles extensions explicitly in its `plugins.py`. Components declare `contract_version="1"` and a component version; assembly validates interfaces. `bootstrap()` only assembles dependencies. Engine does not discover, install, or load plugins.

Use `health-weave` for the distribution, CLI, default runtime root, and keyring service; the Python package is `core`. Keep one project virtual environment, `.venv/`, for development, testing, and execution. Disposable packaging checks must not leave extra environments or build products in the project.

`ops/` holds operational and CI/CD tooling. `ops/skills/` packages the consumer Agent Skill from `SKILL.md.template` and its installation helper. Generate versioned artifacts from the application version in `pyproject.toml`; update the template when user-facing capabilities change. Bundle only the application wheel and consumer resources, never repository configuration or runtime data.

## Source and runtime files

Version source, tests, platform specifications, and development resources. Keep runtime state separate: default `~/.health-weave/record/`, overridden by `--runtime-dir`. Relative `--output-dir` paths resolve under that root. `data/` holds databases and archives; `output/` holds reports and other products. Local synthetic demos may use ignored `.runtime/`.

Templates are bundled resources; generated results belong in output. Runtime directories must not enter source or distribution packages. Editable installation generates `health_weave.egg-info/`; keep required installation metadata locally and ignore it in Git. Remove obsolete build artifacts rather than versioning them.

Use English for all CLI interactions, including prompts, menus, progress, confirmations, and errors. Preserve user-provided names and data as entered. Maintain documentation and guide pages in both English and Chinese. For every bilingual file pair, use the base filename for English and append `-zh` before the extension for Chinese (for example, `guide.html` / `guide-zh.html`, `README.md` / `README-zh.md`). Default entries open the English version; both versions link to each other. Share language-independent resources.

Maintain `README.md` and `AGENTS.md` in English, with matching `README-zh.md` and `AGENTS-zh.md` Chinese versions. Keep descriptions focused on the current design and actual capabilities.

## Platform references

- Oura: [local specification](docs/oura-api/openapi.json), [snapshot notes](docs/oura-api/README.md), [official documentation](https://cloud.ouraring.com/v2/docs).
- WHOOP: [local specification](docs/whoop-api/openapi.json), [snapshot notes](docs/whoop-api/README.md), [official documentation](https://developer.whoop.com/api/).

Before implementing a Link, read the local specification and check the official documentation. Record snapshot, API, and mapping versions and differences. WHOOP includes partner-only endpoints; their presence does not imply access through ordinary user OAuth.

Preserve original specifications. When changing them, validate JSON, references, and available OpenAPI semantics without unrelated whole-file formatting. JSON syntax checks are not full OpenAPI validation; WHOOP's known omissions are documented in its snapshot notes.

## Data and engineering constraints

Reliably archive raw health responses before mapping candidates and committing integrated live data. Scope all processing to the target owner. Preserve field provenance, unit conversions, and selection reasons. Account for pagination, updates, deletion, duplicates, partial failures, retries, and recovery. Distinguish insufficient authorization, no data, unscored values, and missing fields.

Only Link manages platform credentials and raw protocols. Applications must not directly access adapters, credentials, archives, or the health database. Explicit diagnostics use public operations. Real health content, tokens, keys, local databases, private reports, and runtime configuration must not enter Git, ordinary logs, fixtures, or release packages. Tests use synthetic data, platform doubles, and temporary directories. Real authorization and sync require separate user authorization.

Before release, the landing page, privacy policy, and terms must match actual authorization, storage, sharing, and deletion behavior and platform requirements. Placeholders are not final policies.

## Verification

Python 3.11+; file locking currently supports macOS/Linux. From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m pip check
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
.venv/bin/python -m json.tool docs/whoop-api/openapi.json > /dev/null
```

Tests cover account scope, encryption and missing keys, mapping failures, transaction rollback, recovery, idempotency, source revisions/deletion, source selection, component replacement, fixed analysis snapshots, output publication, and CLI behavior. Check installation, demo reports, and local documentation links for delivery.

The default key store is the system keyring. Only synthetic demos may explicitly use `demo_keys=True` or `--demo-keys`; `demo` enables file keys automatically. Never use demo keys with real sources. Framework tests do not validate real OAuth, platform pagination, token rotation, or complete deletion.

## Commits and review

Check `git status` and existing diffs before starting. Preserve unrelated changes. Unless the user explicitly requests no commits, validate and locally commit each independently complete logical change, including documentation and configuration, before ending the task. Commit completed units promptly; do not accumulate unrelated stages. Routine local commits need no additional approval.

Review diffs and staged content before committing; stage only task-related files or hunks. Never commit real health data, credentials, keys, databases, or private generated reports. Only confirmed nonsensitive configuration templates may be versioned.

Check Git status before finishing. Report commit IDs, verification results, and any relevant uncommitted changes. If committing is blocked, explain why and preserve the work. Local commits do not imply authorization to push or publish.

Use short imperative commit messages, such as `Add Oura sync client`. Pull requests explain purpose, affected data/interfaces, validation, and related issues. Include screenshots for UI changes and compatibility/migration implications for model or sync changes.
