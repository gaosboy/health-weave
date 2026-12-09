# Consumer Agent Skill packaging

These tools package the application for an agent that does not have a source checkout. Repository engineering rules are separate in [AGENTS.md](../../AGENTS.md).

| File | Purpose |
| --- | --- |
| [SKILL.md.template](SKILL.md.template) | Consumer instructions; keep aligned with implemented public operations |
| [build.py](build.py) | Builds a wheel from tracked application/resource source and produces a versioned Skill ZIP |
| [install.py](install.py) | Bundled installer for one reusable user environment; expects the wheel in the extracted Skill's `assets/` |

From the repository root, using the project environment:

```sh
.venv/bin/python ops/skills/build.py
```

The output is ignored `dist/health-weave-<version>.skill.zip`; `--output-dir` selects another destination. Both wheel and Skill versions must match `pyproject.toml`. The ZIP contains `health-weave/SKILL.md`, `scripts/install.py`, and `assets/<application-wheel>`. Application assets are packaged inside the wheel as `core.resources`. Repository configuration and runtime data must not be bundled.

Extract `health-weave/` to the consumer agent's Skill location. From that extracted directory, run `python3 scripts/install.py`. The installer reuses `~/.health-weave/runtime/` (overridable with `--prefix`) and installs dependencies; health records separately default to `~/.health-weave/record/`. Do not run the unbundled installer in this source directory as though it contained a wheel.

See [delivery rules](../../docs/agent-guides/delivery.md), [verification](../../docs/agent-guides/verification.md), and [packaging tests](../../tests/test_skill_packaging.py) before changing release behavior. Build artifacts stay unversioned.
