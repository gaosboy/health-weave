# Delivery and documentation

[中文](delivery-zh.md) · [Entry](../../AGENTS.md)

Read for packaging, release preparation, review, or repository documentation maintenance.

## Packaging and release

`ops/` holds operational and CI/CD tooling; the current [Skill tools](../../ops/skills/README.md) build the consumer Agent Skill from `SKILL.md.template` and its installation helper. Generate application/Skill artifacts from the application version in `pyproject.toml`; update the template when user-facing capabilities change.

Bundle only the application wheel and consumer resources/support files, never repository configuration or runtime data. Shared resources live at repository-root `resources/` and are packaged as `core.resources`. Use one project `.venv/`; disposable packaging checks must not leave extra environments or build products in the project. Build products such as `dist/` stay ignored.

Before release, the landing page, privacy policy, and terms must match actual authorization, storage, sharing, and deletion behavior and platform requirements. Placeholders are not final policies. Current local family sharing is trusted local account selection, not remote authentication. Do not describe health purge as authorization revocation or complete erasure.

## Documentation structure and language

- `AGENTS.md` is the concise entry: project scope, universal constraints, directory map, and task-guide routing. Keep specialized procedures out of it.
- `docs/agent-guides/` holds independent task guides. Split by a coherent work unit and shared invariants, not by individual source file or an entire subsystem manual. Each guide states when to read it and links to focused design/runtime/platform references. Do not require loading unrelated guides.
- Keep the AGENTS entry, shared task guides, architecture, and development rules source-neutral. Link to the channel development case for implementation examples. Place source-specific behavior and evidence in dedicated references.
- Maintain English root `README.md` and `AGENTS.md` with matching Chinese `README-zh.md` and `AGENTS-zh.md`. Every task guide also has an English file and matching `-zh.md` Chinese version; update pairs together. For bilingual files generally, English uses the base filename and Chinese adds `-zh` before the extension. Default entries open English; both versions link to each other and share language-independent assets.
- All subdirectory README files are English only, including `docs/agent-guides/README.md`. This rule does not require translating existing non-README design/history documents.
- Add directory README files only where navigation helps: multiple independent information sets or utility workflows. Explain contained files, roles, and usage. Do not add them mechanically to code directories (`core/`), generated directories (`dist/`), or simple image folders.
- Keep directory indexes and root task routes synchronized when moving or adding documents. Use relative local links, avoid duplicating detailed rules, and distinguish target design, current behavior, and historical plans.
- Update the glossary when renaming layers, extension components, or core entities. Update runtime capability docs and consumer instructions when supported behavior changes.

## Commits and review

Check Git status and existing diffs before starting; preserve unrelated changes. Unless explicitly told not to commit, validate and locally commit every independently complete logical change, including documentation/configuration, before ending. Commit complete units promptly rather than accumulating unrelated stages. Routine local commits need no extra approval.

Review diffs and staged content; stage only related files/hunks. Never commit private health/runtime data or credentials. Version configuration templates only after confirming they are nonsensitive. Use short imperative commit messages, such as `Add channel sync tests`.

Pull requests explain purpose, affected data/interfaces, validation, and related issues. Include screenshots for UI changes and compatibility/migration implications for model or sync changes. Check final Git status and report commit IDs, verification results, and relevant uncommitted changes. If committing is blocked, explain why and preserve the work. Local commits do not authorize pushing or publishing.

Use [verification](verification.md) for impact-based checks and [runtime data](runtime-data.md) for privacy and cleanup guarantees.
