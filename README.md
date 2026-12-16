# Health Weave

[中文](README-zh.md)

Health Weave is a local, multi-source health system for agents and families. It preserves source evidence and provides unified queries, analysis, and reports through public operations. Oura binding and channel-first health synchronization are available; the [Apple Health receiver](docs/apple-health-api/README.md) supports local client uploads. WHOOP remains planned.

Oura uses serial collection → encrypted archive → persistent Oura model → mapping → unified integration → query. A separate synthetic demo exercises analysis and HTML reporting. See [runtime capabilities and limits](docs/design/runtime.md).

## Install and run

Python 3.11+ and macOS/Linux are required. Use one project environment for development, tests, and execution:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

You can also use `.venv/bin/python -m core` with the same arguments. The demo creates two accounts, uses one as the caller to maintain the other's data, and produces three synthetic step-count observations (60, 70, 80 steps) and an HTML report with a mean of 70 steps. Repeated runs reuse the demo accounts and connection. JSON output includes the report's absolute path.

The demo uses file keys exclusively for synthetic sources. Normal execution uses the system keyring and fails if keys are unavailable. The core unified database and reports rely on local permissions and disk protection; they are not encrypted. Raw archives and Oura channel payloads are encrypted.

## Bind Oura

Run in your own local interactive terminal (no demo keys):

```sh
.venv/bin/health-weave oura bind
.venv/bin/health-weave oura status
.venv/bin/health-weave oura guide --language en
```

The wizard creates a primary default Account on first use, or asks you to choose one for an existing runtime. It separately selects the owner. Each Account binds one Oura user; multiple Accounts retain independent grants. Use `--actor ACTOR_ID` before `oura` and `--account OWNER_ID` after `bind` to select caller and owner explicitly. To add a family member, run `--actor ACTOR_ID accounts create "Name"` first.

Register an Oura application when prompted. CLI interactions use English; documentation and guides have English and Chinese versions. At the browser consent step, choose which permissions to grant. The authorization URL omits `scope`, so Health Weave does not restrict the permission list; the available options depend on the Oura application. Personal information access is needed to verify the bound user. Identity and resource access are checked through the actual API response; token scope metadata is retained without treating it as proof of endpoint denial. Allow all is optional. The wizard can reuse an application's encrypted credentials, presents three steps with terminal colors (respecting `NO_COLOR`), and reports remaining callback wait time. The [English offline registration guide](resources/oura-registration.html) and [Chinese version](resources/oura-registration-zh.html) include four shared screenshots and link to each other. `oura guide` exports both pages, their stylesheet, and images for offline use (English opens by default; use `--language zh` for Chinese). Register exactly `http://localhost:8765/callback` (or the port printed with `oura bind --port PORT`). This matches OuraApp. If your application is registered with the earlier `/oura/callback` path, explicitly select `oura bind --callback-path /oura/callback`; paths must match exactly. Enter Client ID and Secret in the terminal; Secret input is hidden, then a confirmation hint shows the first/last four characters (`abcd-********-wxyz`); inputs of eight characters or fewer are fully masked. Press `r` at confirmation to re-enter, including when reusing an application. Surrounding paste whitespace is trimmed; internal whitespace/control characters are rejected. Only the confirmed value is saved. Do not send secrets or callback URLs to an agent. The wizard opens consent after five seconds and closes its loopback receiver five seconds after confirmed success, or on denial, cancellation, timeout or failure. The success page attempts to close after three seconds. Browser and terminal must run on the same computer, unless you arrange loopback forwarding.

The independent `data/providers/oura/auth.sqlite3` stores encrypted secrets/tokens using a system-keyring key, with separate bindings per Account. New binding sessions default to Cloud consent (`legacy`), including when reusing a saved application. If your application requires the modern server, explicitly select `oura bind --oauth-server modern`. A session keeps its original token endpoint through exchange and refresh. Callback issuer is checked against an exact allowlist: Cloud entry accepts Oura’s modern issuer and the historical Cloud value; explicit modern entry accepts only the modern issuer. Cloud entry may redirect into the modern authorization server; this does not select a different token endpoint. Binding never sends a `scope` parameter on either modern or legacy servers. Choose access on the Oura consent page; `--items` is only a synchronization filter and is not accepted by `oura bind`. Binding itself does not synchronize health data. Existing grants keep their permissions until you explicitly rebind. `OAUTH_SCOPE_INVALID` means the platform rejected the scope; verify the application permissions and selected server, then retry binding; the CLI does not silently add a fixed scope. It is distinct from user denial. Token client authentication failures (`OAUTH_TOKEN_CLIENT_INVALID`/`OAUTH_TOKEN_UNAUTHORIZED`) are distinguished from identity-token rejection (`OAUTH_IDENTITY_UNAUTHORIZED`). Recheck Client ID/Secret for client errors; a code-bearing callback alone does not mean token exchange succeeded. `oura status --account OWNER_ID` shows safe metadata. After a saved-token or core-commit failure, use `oura recover --account OWNER_ID` with the original caller; unsaved/expired tokens require reauthorization. Reauthorization preserves the connection and cannot change owners. Health synchronization refreshes expiring tokens inside Link; ambiguous single-use refresh outcomes require reauthorization. Secret rotation, disconnection and authorization deletion are not implemented. Purging health data does not revoke the platform grant. See [binding design and schema](docs/oura-api/binding.md).

## Synchronize Oura

Run these commands only when you authorize access to the selected health data. For an existing identity-only grant, bind again in your own terminal and choose the desired permissions:

```sh
.venv/bin/health-weave oura bind
.venv/bin/health-weave oura sync --mode range --start 2026-11-01 --end 2026-11-30 --items daily_activity,sleep,heartrate
.venv/bin/health-weave oura sync --mode full --start 2020-01-01 --items daily_activity,sleep,heartrate
.venv/bin/health-weave oura sync --mode incremental --items daily_activity,sleep,heartrate --overlap-days 7
```

`oura sync` now prints human-readable output by default: request progress goes to stderr and the final resource table goes to stdout. Each data request shows its resource, logical window, page, attempt, download status, bytes and elapsed time; saved pages show received records and new channel revisions. Retries and window splitting are visible. Collection and integration have separate statuses, and received counts may include API overlap. Use `oura sync --json` to retain the structured result without progress. Colors use foreground/background accents only on capable terminals; redirection, `NO_COLOR`, or `TERM=dumb` produce plain text. Ctrl-C returns exit code 130 and retains committed pages. This presentation change does not adjust source date-window boundaries.

Sync date ends include the named day; public Python ranges and query date ends are exclusive. Timestamp ends are exclusive and require an offset. `full` requires an explicit historical start; `incremental` requires a collection baseline for each selected ranged resource and revisits seven days by default. Omitted `--items` selects all 19 resources; `sources` lists supported names. Device/profile snapshots have no historical coverage. Use `--timezone` to specify date-to-sample boundaries (default UTC).

Resources, time slices and cursor pages are strictly serial. Each raw page is archived, committed to the complete private Oura model, then mapped into typed unified entities. A mapping failure preserves channel data for offline `recover`. Results distinguish `collected_through` and `integrated_through`, pending work and per-resource errors; partial/failed runs exit nonzero. The [mapping inventory](docs/oura-api/mapping.md) identifies fields retained only in the channel model and mapping-work limits.

Use `--actor ACTOR_ID` before the command and `--account OWNER_ID` after `sync` for family maintenance. For Oura sync, `--account ACCOUNT_ID` selects that Account's linked Oura; omitted, empty or valueless `--account` uses the configured default Account, independently of `--actor`. Explicit `--account self` selects the caller. An existing configured default caller is used when `--actor` is omitted; sync never creates accounts. A missing default or unbound target is an explicit error. Generic `sync --source oura` supports the same synchronization selection options and retains its JSON output. Read unified entities with `query --entity sleep_episode` or Python `ops.health.query(...)`; device records use `ops.devices.query(...)`. Unified scalar measurements retain method/context: HRV SDNN, RMSSD and unknown methods are distinct, and platform scores are not interchangeable. Use `apple-health serve --token-file PATH` for paired Apple Health uploads.

Use `query --entity heart_rate` for Oura points and sleep window statistics. A main sleep minimum also yields a resting estimate under `query --entity heart_rate_estimate`. Use a fresh demo directory for the step-count example. Earlier BPM observations and series have no conversion layer.

Validation uses synthetic platforms and temporary stores. Real Oura pagination, consent and token rotation still require separately authorized platform validation. This round leaves consumer SKILL instructions and artifacts unchanged.

## Commands and runtime data

Global options precede the subcommand:

```sh
.venv/bin/health-weave --help
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" sources
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID accounts list
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" --actor ACTOR_ID query --account OWNER_ID
```

`Account` is the only system account model. `actor_account_id` identifies the caller; `account_id` identifies the data owner. Family members can maintain each other's data. `self` always means the caller. Ordinary health operations require an active caller; only initial account creation can omit it. Other commands include `connect`, `sync`, `recover`, `explain`, `analyze`, and `purge`; see their `--help` output.

Export a private offline Chinese health journal with `health-weave --actor CALLER_ID dashboard --account OWNER_ID --timezone Asia/Shanghai`. The owner defaults to the caller and the time zone to local time. Open the returned HTML file locally with JavaScript enabled. Rerun after synchronization to refresh. Keep the file private.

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

Adapters and applications assemble ordinary Python components in their own `plugins.py` modules. Engine receives adapter instances and does not load plugins or execute analyzers. API and Skill are trusted in-process Python entry points; Oura binding uses a temporary local OAuth callback server. A versioned Agent Skill bundles the application for installation.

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
- [Engineering entry](AGENTS.md), [task guides](docs/agent-guides/README.md), and [documentation index](docs/README.md).
- [Oura specification notes](docs/oura-api/README.md) and [WHOOP specification notes](docs/whoop-api/README.md).

Tests use synthetic data and temporary directories. Real platform authorization and synchronization require separate user authorization and platform-specific validation.

## Reset local test state

The development helper [tests/reset_runtime.py](tests/reset_runtime.py) requires explicit cleanup targets and previews changes by default:

```sh
.venv/bin/python tests/reset_runtime.py --unified-data
.venv/bin/python tests/reset_runtime.py --oura-data --unified-data
.venv/bin/python tests/reset_runtime.py --oura-data --unified-data --oura-auth --outputs
.venv/bin/python tests/reset_runtime.py --oura-auth
.venv/bin/python tests/reset_runtime.py --oura-auth --apply
.venv/bin/python tests/reset_runtime.py --oura-auth --outputs --apply
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all
.venv/bin/python tests/reset_runtime.py --runtime-dir "$PWD/.runtime/demo" --all --apply
```

Without `--runtime-dir` it selects `~/.health-weave/record/`; targets apply across all Accounts in that runtime. Stop clients and OAuth callback processes first. `--oura-data` clears the Oura channel database, raw archives and sync jobs while preserving Accounts and authorization; existing unified references require `--unified-data` too. `--unified-data` clears unified health data/projections/receipts/jobs from all sources, preserving channel payloads and archives and requeuing Oura revisions for offline recover; Accounts, defaults, connections and policies remain. `--oura-auth` additionally removes Oura credentials, grants and connections; channel/archive dependencies require `--oura-data`. `--outputs` removes registered internal outputs. Selective flags compose in dependency order; `--all` must be used alone. See [cleanup and recovery details](tests/README.md#reset-a-disposable-local-test-runtime).

`--all` removes runtime data, registered internal outputs, and `apps/`, including all Accounts. It retains the writer lock file so concurrent processes cannot switch to a different lock inode; the next initialization starts with no Accounts. Unrelated root files, external output directories, system-keyring keys and platform grants are preserved. The preview lists preserved external output roots; a damaged index produces a warning, and unrecognized output locations remain untouched. Source, environment and home-directory roots are rejected; symlinks are not followed into other directories. If cleanup fails partway, fix the cause and rerun the idempotent command. This is a repository test helper, not a consumer Skill command or a platform revocation tool.

To add a cleanup parameter, add a `CleanupTarget` entry with preview and execution functions in `TARGETS`, and cover its affected/preserved state in [tests/test_reset_runtime.py](tests/test_reset_runtime.py). The script is not included in application wheels or consumer Skill packages.

## Agent Skill package

Build the consumer Skill with the project environment:

```sh
.venv/bin/python ops/skills/build.py
```

The result is `dist/health-weave-<version>.skill.zip`, a ZIP archive containing a `health-weave/` Skill directory, an application wheel, and an installation helper. Extract the directory into the agent's Skill location. The agent follows `SKILL.md` and runs `python3 scripts/install.py` from that directory; no source checkout is needed. Installation uses one reusable `~/.health-weave/runtime/` environment and downloads Python dependencies. Records default to `~/.health-weave/record/`.

Maintain the consumer instructions in `ops/skills/SKILL.md.template`; the builder renders `SKILL.md` and takes the application and Skill version from `pyproject.toml`. Keep the template aligned with implemented capabilities. The current package supports synthetic sources, synchronization, queries, reports, and personalized data-consumption scripts; Oura interactive authorization is available; Oura synchronization is available through the CLI. WHOOP authorization is not implemented. Build products are ignored by Git.

For an explicitly authorized client-authentication diagnostic, `oura diagnose-application --client-id CLIENT_ID` uses stored credentials for exactly two requests with synthetic invalid codes (form and Basic), never the user's callback code. It returns only safe status/error codes and saves no tokens. Do not run this automatically during ordinary binding.
