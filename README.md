# Health Weave

[中文](README-zh.md)

Health Weave is a local, multi-source health system for agents and families. It preserves source evidence and provides unified queries, analysis, and reports through public operations. Oura and WHOOP are planned integrations.

The runnable pipeline uses synthetic sources: collection → encrypted archive → mapping → integration → query → analysis → HTML report. Platform OAuth and real health-data synchronization are not implemented. See [runtime capabilities and limits](docs/design/runtime.md).

## Install and run

Python 3.11+ and macOS/Linux are required. Use one project environment for development, tests, and execution:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

You can also use `.venv/bin/python -m core` with the same arguments. The demo creates two accounts, uses one as the caller to maintain the other's data, and produces three synthetic resting-heart-rate observations (60, 70, 80 bpm) and an HTML report with a mean of 70 bpm. Repeated runs reuse the demo accounts and connection. JSON output includes the report's absolute path.

The demo uses file keys exclusively for synthetic sources. Normal execution uses the system keyring and fails if keys are unavailable. The database and reports rely on local permissions and disk protection; they are not encrypted.

## Commands and runtime data

Global options precede the subcommand:

```sh
.venv/bin/health-weave --help
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" sources
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID accounts list
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID query --account OWNER_ID
```

`Account` is the only system account model. `actor_account_id` identifies the caller; `account_id` identifies the data owner. Family members can maintain each other's data. `self` always means the caller. Ordinary health operations require an active caller; only initial account creation can omit it. Other commands include `connect`, `sync`, `recover`, `explain`, `analyze`, and `purge`; see their `--help` output.

JSON `ok` indicates whether the call returned normally. Sync jobs also expose `status` and `errors`; failed or partial jobs produce a nonzero CLI exit code.

The default runtime root is `~/.health-weave/record/`. `--runtime-dir` overrides it; relative `--output-dir` paths resolve under that root.

```text
<runtime_root>/
  data/
    core.sqlite3
    providers/<source>/
    archive/<source>/<connection_id>/*.enc
    output-roots.json
    demo-keys/                  # synthetic demo only
    demo-session.json          # demo account IDs
  output/<account_id>/reports/<cache_key>/
    report.html
    manifest.json
```

Runtime data stays outside `core/` and installation packages. Project demos use ignored `.runtime/`. `output-roots.json` tracks output locations for cleanup across restarts; preserve it while keeping the associated runtime data.

## Project layout

```text
core/
  language/          # models, contracts, and validation
  engine/            # accounts, persistence, sync, integration, and recovery
  adapters/          # source and merge implementations
  toolchain/         # public operations
  applications/      # CLI/API/Skill, analyzers, and reports
  infrastructure/    # files, encryption, and key stores
  bootstrap.py       # dependency assembly
  config.py          # runtime paths
  __main__.py        # python -m core
docs/                # design, terminology, and platform specifications
ops/                 # operational tooling and Skill packaging
tests/               # synthetic regression tests
```

Adapters and applications assemble ordinary Python components in their own `plugins.py` modules. Engine receives adapter instances and does not load plugins or execute analyzers. API and Skill are trusted in-process Python entry points; no HTTP service is provided. A versioned Agent Skill bundles the application for installation.

`health-weave` is the distribution and command name; `core` is the Python package. Editable installation generates ignored `health_weave.egg-info/` metadata. Keep it while using the editable installation; it is recreated by installation and is not source code.

## Verify and extend

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m pip check
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
.venv/bin/python -m json.tool docs/whoop-api/openapi.json > /dev/null
```

- [Design index](docs/design/README.md), [architecture](docs/design/architecture.md), [health model](docs/design/health-model.md), and [glossary](docs/glossary.md).
- [Runtime examples and limits](docs/design/runtime.md) distinguish implemented behavior from the target design.
- [Engineering guidelines](AGENTS.md).
- [Oura specification notes](docs/oura-api/README.md) and [WHOOP specification notes](docs/whoop-api/README.md).

Tests use synthetic data and temporary directories. Real platform authorization and synchronization require separate user authorization and platform-specific validation.

## Agent Skill package

Build the consumer Skill with the project environment:

```sh
.venv/bin/python ops/skills/build.py
```

The result is `dist/health-weave-<version>.skill.zip`, a ZIP archive containing a `health-weave/` Skill directory, an application wheel, and an installation helper. Extract the directory into the agent's Skill location. The agent follows `SKILL.md` and runs `python3 scripts/install.py` from that directory; no source checkout is needed. Installation uses one reusable `~/.health-weave/runtime/` environment and downloads Python dependencies. Records default to `~/.health-weave/record/`.

Maintain the consumer instructions in `ops/skills/SKILL.md.template`; the builder renders `SKILL.md` and takes the application and Skill version from `pyproject.toml`. Keep the template aligned with implemented capabilities. The current package supports synthetic sources, synchronization, queries, reports, and personalized data-consumption scripts; Oura/WHOOP authorization is not yet available. Build products are ignored by Git.
