# Repository Split Implementation Plan

> **For agentic workers:** Execute this repository migration inline, following superpowers:verification-before-completion. The user has authorized the split and local history reconstruction. The user selected local-only commits; do not push.

**Goal:** Keep the standalone Oura application and Oura-only history in `../OuraApp/`; move the multi-source system into this repository with origin `git@github.com:gaosboy/health-weave.git`.

**Architecture:** Import the current framework onto this repository's existing initial commit. Reconstruct the Oura branch from its original Oura commits, removing mixed design content and dropping multi-source-only commits. Keep the original repository metadata and tracked tree in a private sibling backup outside both repositories.

**Tech Stack:** Git, Python 3.11+, unittest, setuptools.

**Spec:** User's 2026-11-27 repository split request.

## Global Constraints

- Preserve Oura private configuration, databases, reports, keys and virtual environment in place.
- Keep runtime state, generated artifacts and private backup files outside version control.
- Preserve application source bytes and public operations; do not perform real authorization or platform synchronization.
- Retain the existing Health Weave LICENSE and initial commit.
- Keep shared Oura OpenAPI resources and their exporter tests available in both repositories.

## Task 1: Import Health Weave

**Files:** `health_app/`, `tests/`, `scripts/export_openapi.py`, `pyproject.toml`, current multi-source designs, Oura/WHOOP specifications, `README.md`, `AGENTS.md`, `.gitignore`.

- [x] Back up all refs with `git bundle create <private-backup>/original-history.bundle --all`, copy original Git metadata, archive tracked files and fingerprint private files without logging contents.
- [x] Import framework source and tests; omit `archive/oura-v1/` and Oura-only historical designs/plans. Preserve LICENSE; update project identity and independent-repository references.
- [x] Move identified local framework build artifacts and previous synthetic verification runtimes into ignored directories here. Rebase saved output-directory indexes to their new location; preserve encrypted archives, database and key bytes.
- [x] Install into a new `.venv-framework/`; run `.venv-framework/bin/python -m unittest discover -s tests` and `.venv-framework/bin/health-app --runtime-dir "$PWD/.runtime/demo" demo`.
- [x] Validate both JSON specifications, local references, Oura exporter output in a temporary directory, local document links and distribution contents; compare source/spec bytes with the original snapshot.
- [x] Review and commit only source, tests, non-sensitive templates and documentation on top of this repository's existing main.

## Task 2: Restore standalone Oura

**Files:** `../OuraApp/oura_app/`, `tests/`, `skill_package/`, `scripts/`, `requirements.txt`, Oura design documents, configuration templates, README and repository guidelines.

- [x] Build a staged Oura repository starting from the original Oura documentation and commit-policy commits. Recreate application and design commits with only Oura content, preserving author metadata.
- [x] Restore the Oura application to the repository root; retain Oura API documentation/exporter/tests. Remove multi-source source, plans and terminology from all retained historical trees.
- [x] Run `python3 -m unittest discover -s tests`, `python3 -m oura_app.action --help`, temporary OpenAPI export, JSON and document-link checks; compare original archived source and private-file fingerprints.
- [x] Commit standalone README/guidelines on the reconstructed Oura main; replace current tracked files and Git metadata only after staging verification. Preserve the original Git metadata in the external backup.
- [x] Check `git log --all` and every retained tree for multi-source content, validate Git objects, and confirm the original remote main remains an ancestor so no force push is required.
- [x] Verify both working trees are clean and both remotes correct; report final commit IDs, tests, backup location and push state.

## Verification record (2026-11-27)

- Oura standalone main: `8520927`, six retained Oura-only commits including the two unchanged initial commits. Every retained tree was scanned for multi-source source/design markers; original remote main is still an ancestor.
- Oura: 49 tests passed after installation at `../OuraApp/`; CLI help, Oura JSON/export checks and local document links passed. Existing SQLite connection ResourceWarnings remain; application behavior was not changed.
- Health Weave: 43 tests passed in a freshly created editable-install environment. Fresh and relocated synthetic demos produced valid reports. A wheel was built, inspected against the package allowlist, installed in a second clean environment and run from outside the repository.
- Oura/WHOOP source specifications and framework/application source were compared byte-for-byte with the original snapshot. Both JSON files and all WHOOP local references passed; this is not a complete OpenAPI semantic validation or platform integration test.
- All 1,333 original Oura private-file fingerprints remained unchanged. The previous synthetic verification data moved to ignored `.runtime/previous-verification/`; output-directory indexes were rebased. Build artifacts are ignored under `build/`.
- Original refs, Git metadata, tracked source and verification data were backed up in a private sibling directory outside both repositories. No backup, runtime data, key, database, private configuration or generated report was staged.
- Both repositories use `main` and their specified GitHub origins. The user selected local-only splitting and commits; neither repository was pushed. No force push is needed.

The imported Oura generated `overview.md` retains two pre-existing trailing spaces so it remains byte-identical to the upstream snapshot/exporter output; all other imported changes pass the whitespace check.
