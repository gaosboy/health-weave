# Repository guide

[中文](AGENTS-zh.md)

## Project and current scope

Health Weave is a local, multi-source health system for agents and families. Source adapters bind accounts and collect data in serial pages. Each channel persists complete revisions before its integrator produces typed unified records. Public operations support unified queries, association lookup, and offline reintegration. The synthetic demo exercises archives, analysis, and local reporting. Check [runtime capabilities](docs/design/runtime.md) for implemented behavior.

`Account` is the only system account model. `account_id` identifies the data owner; `actor_account_id` identifies the caller. Family members may maintain each other's data. `self` always means the caller; selecting another owner does not switch identity. All processing stays scoped to the target owner.

## Rules for every task

- Check Git status and existing diffs before starting; preserve unrelated changes.
- Applications access health data through ToolChain public operations. Only Link manages platform credentials and raw protocols. Archive raw health responses reliably before mapping and committing live data.
- Never put real health content, tokens, keys, databases, private reports, or runtime configuration in Git, ordinary logs, fixtures, or release packages. Tests use synthetic data, platform doubles, and temporary directories. Real authorization and synchronization require separate user authorization.
- Keep runtime state outside source and packages. Default: `~/.health-weave/record/`; synthetic demos may use ignored `.runtime/`. Use system keyring normally; demo keys are only for synthetic sources.
- Use Python 3.11+ on macOS/Linux and one project `.venv/` for development, tests, and execution. The distribution, CLI, runtime base directory, and keyring service use `health-weave`; the Python package is `core`.
- For every feature or behavior change, follow [independent development and evaluation](docs/agent-guides/independent-evaluation.md). Use a main agent, an evaluation agent, and a development agent. Each unit must receive an independent `PASS` before delivery.
- Validate each complete logical change, review its diff and staged content, and commit it locally unless the user explicitly requests no commits. Stage only related files. Check final Git status and report commit IDs, verification, and remaining changes. Explain blocked commits and preserve the work. Local commits do not authorize pushing or publishing.

## Main agent role and operating rules

The Session that receives the user's feature request is the main agent. A Session explicitly dispatched as the evaluation or development agent follows the shared repository rules and loads only its assigned role guide. The rules in this section apply to the main agent.

1. **Clarify and design.** Run the main Session with cross-session memory enabled. Discuss and clarify the request with the user. Record the original requirements, decisions, development plan, and specification in local documents. Break complex work into ordered, independently verifiable units with clear scope, dependencies, expected outcomes, and a Git baseline. A small change may use one unit.
2. **Obtain user review.** Present every new or revised workflow document to the user, including documents drafted by either child agent. Work with the user and the author to refine the document until the user explicitly confirms the reviewed version. Record that confirmation before dispatching the next workflow step.
3. **Dispatch one unit at a time.** The main agent owns the overall plan and the active unit's specification. Give each unit a fresh pair of independent evaluation and development Sessions with cross-session memory disabled. Start evaluation after the user confirms the unit documents. The evaluation agent writes normal and abnormal cases and freezes the contract after user confirmation. Dispatch development after that confirmation.
4. **Route by role and document.** In each dispatch prompt, state the role, unit ID, phase, and permitted artifact paths. Instruct the evaluation agent to load [Evaluation agent](docs/agent-guides/evaluation-agent.md) and the development agent to load [Development agent](docs/agent-guides/development-agent.md), in one language. Use reviewed and confirmed versions for handoff. Keep the main conversation, its memories, and other units' or roles' conversations out of those Sessions.
5. **Preserve context within the unit.** Record each role's exact Session ID and resume that same Session for every further round of that role in the unit. Resume evaluation after the user confirms the submission. If evaluation fails, use the confirmed report to resume development for repairs, then resume evaluation after the user confirms the new submission. Keep the two histories separate and use only local documents for handoffs. Start both roles afresh for the next unit.
6. **Advance after acceptance.** Close the unit after the evaluation report passes the exact submitted candidate and the user confirms the report. Use the accepted changes as the next unit's baseline. The main agent reports progress, resolves user decisions and external blockers, and delivers the accepted results. The evaluation agent owns the verdict.

Use the [dispatch and handoff guide](docs/agent-guides/independent-evaluation.md) for file names, automatic launch and resume, and the manual fallback.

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
| Implement or change Link, channel integrators, OAuth, sync, or platform specifications | [Source integration](docs/agent-guides/source-integration.md) |
| Change CLI/API/Skill operations, analyzers, reports, or consumer assets | [Applications and reports](docs/agent-guides/applications.md) |
| Change storage, paths, encryption, recovery, purge, or local maintenance | [Runtime data and security](docs/agent-guides/runtime-data.md) |
| Select and run checks, validate installation, demo, or documentation | [Verification](docs/agent-guides/verification.md) |
| Package/release, review a change, or maintain repository documentation | [Delivery and documentation](docs/agent-guides/delivery.md) |

## Documentation conventions

Use English for CLI prompts, menus, progress, confirmations, and errors; preserve user-entered names/data. Bilingual files use the base filename for English and `-zh` before the extension for Chinese. Default entries open English; language versions link to each other and share language-independent resources.

Root `README.md` and `AGENTS.md` are English with matching `README-zh.md` and `AGENTS-zh.md`. Task guides in `docs/agent-guides/` also have matching English and `-zh.md` Chinese files. All subdirectory README files are English only. Update both versions together; keep the entry concise and detailed rules in the appropriate guide. Update the [glossary](docs/glossary.md) when renaming layers, extension components, or core entities.
