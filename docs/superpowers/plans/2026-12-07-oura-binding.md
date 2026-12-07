# Oura Binding Implementation Plan

> Execute inline using executing-plans, TDD and verification-before-completion. User has authorized the complete design and implementation.

**Goal:** Bind multiple Oura users to distinct local Accounts through one interactive command.
**Architecture:** Public operations enter Engine; an injected Oura Link owns credentials and OAuth. A short-lived loopback server and terminal wizard coordinate user interaction.
**Tech stack:** Python 3.11+, sqlite3, urllib, cryptography, system keyring, unittest.
**Spec:** ../specs/2026-12-07-oura-binding-design.md

## Constraints

Use the existing .venv; preserve layer boundaries and source snapshots. No real credentials or OAuth during verification. One Account per Oura user and one Oura user per Account. Bootstrap only assembles dependencies.

## Tasks

- [x] Add failing account initialization, authorization isolation, encrypted storage, OAuth/PKCE, conflict and recovery tests in tests/test_oura.py. Run `.venv/bin/python -m unittest discover -s tests -p test_oura.py` to confirm missing behavior.
- [x] Implement default account selection in engine/service.py and storage/schema.py; expose accounts.initialize/default through toolchain/operations.py. Preserve old stores with an additive settings table, keeping schema version 1 compatible.
- [x] Add adapters/link/oura/{store,oauth,__init__}.py. Inject network and keys; implement prepare/complete/recover/cancel and enforce unique owner/platform IDs. Register Oura in adapters/plugins.py and validate its optional authorization capability. Expose generic authorization operations through Engine and ToolChain, without credentials in JSON dispatch.
- [x] Run targeted tests, review the diff and commit the tested authorization subsystem.
- [x] Add failing real loopback HTTP, timeout, denial, invalid-state and CLI wizard tests. Implement infrastructure/oauth_callback.py and applications/cli/oura.py; add `oura bind`, `oura status`, `oura recover`, `oura guide` routing. Reject demo keys and noninteractive binding before prompting.
- [x] Bundle applications/resources/oura-registration.html with editable screenshot slots and package-data configuration. Verify terminal wizard invokes public operations and server closes its socket.
- [x] Update consumer Skill, bilingual README/AGENTS, runtime, glossary and Oura snapshot notes to distinguish binding from health sync. Explain local-only callbacks, grant uncertainty and recovery. Verify HTML rendering, installation, complete unittest suite, pip check, synthetic demo, local documentation links and both source JSON files.
- [x] Review staged content for sensitive data, commit completed changes, and report commit IDs and clean status. Do not push or initiate real authorization.

## Verification evidence

- Full unittest suite: 67 tests pass, including 21 Oura authorization/callback/wizard tests; ResourceWarning promoted to errors.
- Editable installation, pip check, synthetic CLI demo and both original JSON syntax checks pass.
- Consumer Skill builds with the bundled wheel and HTML guide; wheel-only imports outside the checkout work, and packaged application files match source. No runtime data is packaged.
- HTML inspected at 1200px desktop and 390px mobile, with no horizontal overflow; four screenshot slots remain for user-provided portal images.
- Independent code review findings reproduced with failing regressions, then fixed: generic-connect residue, older-grant replacement, blocked recovery and repeated shared-connection recovery. Consumer Skill scenario checked before/after for multi-account binding, secret handling, SSH and interrupted OAuth.
- Changed local documentation links resolve. No real OAuth, credentials, keyring changes, push or publication performed. Feature branch retained.
