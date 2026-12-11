# Repository guide

[中文](AGENTS-zh.md)

## Project and current scope

Health Weave is a local, multi-source health system for agents and families. The synthetic demo covers encrypted archives, Observation integration, queries, analysis, and HTML reports. Oura OAuth binding and serial channel-first health synchronization are implemented; WHOOP and Apple Health connectors are not implemented. Channel data is persisted completely before mapping into the unified model. Target designs do not imply implemented capabilities; consult [runtime capabilities](docs/design/runtime.md) when assessing support.

`Account` is the only system account model. `account_id` identifies the data owner; `actor_account_id` identifies the caller. Family members may maintain each other's data. `self` always means the caller; selecting another owner does not switch identity. All processing stays scoped to the target owner.

## Rules for every task

- Check Git status and existing diffs before starting; preserve unrelated changes.
- Applications access health data through ToolChain public operations. Only Link manages platform credentials and raw protocols. Archive raw health responses reliably before mapping and committing live data.
- Never put real health content, tokens, keys, databases, private reports, or runtime configuration in Git, ordinary logs, fixtures, or release packages. Tests use synthetic data, platform doubles, and temporary directories. Real authorization and synchronization require separate user authorization.
- Keep runtime state outside source and packages. Default: `~/.health-weave/record/`; synthetic demos may use ignored `.runtime/`. Use system keyring normally; demo keys are only for synthetic sources.
- Use Python 3.11+ on macOS/Linux and one project `.venv/` for development, tests, and execution. The distribution, CLI, runtime base directory, and keyring service use `health-weave`; the Python package is `core`.
- For every feature or behavior change, run [independent development and evaluation](docs/agent-guides/independent-evaluation.md). Start the evaluator in a separate Session before implementation. It writes the evaluation contract and normal and abnormal cases first. The developer and evaluator exchange information through local handoff documents, with no shared conversation context or memory. Deliver only a candidate that the evaluator has passed.
- Validate each complete logical change, review its diff and staged content, and commit it locally unless the user explicitly requests no commits. Stage only related files. Check final Git status and report commit IDs, verification, and remaining changes. Explain blocked commits and preserve the work. Local commits do not authorize pushing or publishing.

## Repository map

| Top-level directory | Purpose / directory guide |
| --- | --- |
| `core/` | Python implementation: Language contracts, Engine, adapters, ToolChain, applications, infrastructure, and dependency assembly. Layer boundaries are in the architecture task guide below. |
| [docs/](docs/README.md) | Design, runtime behavior, glossary, platform references, and task guides. |
| `ops/` | Operational tooling; currently [consumer Skill packaging](ops/skills/README.md). |
| [resources/](resources/README.md) | Shared static consumer resources, packaged as `core.resources`. |
| [tests/](tests/README.md) | Synthetic regression suites and local test-state maintenance tools. |

Directories that need navigation describe their files and functions in their own `README.md`. Code-only directories such as `core/`, generated output such as `dist/`, and simple asset folders do not need README files. Do not create them mechanically.

## Read details when the task needs them

Start with this entry, choose the relevant guide below, then follow its focused references. Read one language version; do not preload every guide or every design document. For tasks spanning boundaries, read the relevant combination. The [guide directory index](docs/agent-guides/README.md) lists both languages.

| Task | Detailed guide |
| --- | --- |
| Develop a feature or change behavior | [Independent development and evaluation](docs/agent-guides/independent-evaluation.md) |
| Change layers, models, account semantics, or extension contracts | [Architecture and contracts](docs/agent-guides/architecture.md) |
| Implement or change Link, channel integrators, OAuth, sync, or platform specifications | [Source integration](docs/agent-guides/source-integration.md) · [Oura case](docs/agent-guides/oura-integration-case.md) |
| Change CLI/API/Skill operations, analyzers, reports, or consumer assets | [Applications and reports](docs/agent-guides/applications.md) |
| Change storage, paths, encryption, recovery, purge, or local maintenance | [Runtime data and security](docs/agent-guides/runtime-data.md) |
| Select and run checks, validate installation, demo, or documentation | [Verification](docs/agent-guides/verification.md) |
| Package/release, review a change, or maintain repository documentation | [Delivery and documentation](docs/agent-guides/delivery.md) |

## Documentation conventions

Use English for CLI prompts, menus, progress, confirmations, and errors; preserve user-entered names/data. Bilingual files use the base filename for English and `-zh` before the extension for Chinese. Default entries open English; language versions link to each other and share language-independent resources.

Root `README.md` and `AGENTS.md` are English with matching `README-zh.md` and `AGENTS-zh.md`. Task guides in `docs/agent-guides/` also have matching English and `-zh.md` Chinese files. All subdirectory README files are English only. Update both versions together; keep the entry concise and detailed rules in the appropriate guide. Update the [glossary](docs/glossary.md) when renaming layers, extension components, or core entities.
