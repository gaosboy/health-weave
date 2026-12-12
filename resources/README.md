# Shared consumer resources

Static project-wide assets live here and are packaged as `core.resources`. Generated exports and reports belong in runtime output, not this directory.

| File / directory | Purpose |
| --- | --- |
| [dashboard-zh.html](dashboard-zh.html) | Offline Chinese dashboard template with inline styles and scripts |
| [oura-registration-zh.html](oura-registration-zh.html) | Chinese offline Oura application-registration guide |
| [oura-registration.html](oura-registration.html) | English version; the pages link to each other |
| [oura-registration.css](oura-registration.css) | Shared guide stylesheet |
| `imgs/img-1.png` through `imgs/img-4.png` | Four shared registration screenshots |
| `__init__.py` | Resource-package marker; packaging maps this root directory to `core.resources` |

`oura guide` exports both pages, their stylesheet, and images into runtime output and opens English by default; `--language zh` opens Chinese. English uses the base filename, and Chinese adds `-zh` before the extension. Update shared references and both pages together. Verify source and installed-wheel access with [resource tests](../tests/test_shared_resources.py) and [Skill packaging tests](../tests/test_skill_packaging.py).

Keep shared templates, offline guides, styles, and images here rather than under an application. Never store credentials, runtime configuration, databases, private health data, or generated private reports here. See [application guidance](../docs/agent-guides/applications.md) for usage and publication rules.
