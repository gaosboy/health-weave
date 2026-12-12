# Agent task guides

Start at [AGENTS.md](../../AGENTS.md) ([Chinese](../../AGENTS-zh.md)). Load only the guide(s) required for the current task, in one language. Each guide contains a coherent set of rules and links to deeper references rather than requiring every design document up front.

| Task boundary | English | Chinese |
| --- | --- | --- |
| Main role for evaluation-driven tasks | [Main agent](main-agent.md) | [Main agent](main-agent-zh.md) |
| Dispatch units, independent Sessions and document handoff | [Independent development and evaluation](independent-evaluation.md) | [Independent development and evaluation](independent-evaluation-zh.md) |
| Assigned evaluation role, contracts, cases and verdicts | [Evaluation agent](evaluation-agent.md) | [Evaluation agent](evaluation-agent-zh.md) |
| Assigned development role, implementation and repair | [Development agent](development-agent.md) | [Development agent](development-agent-zh.md) |
| Layers, models, identity, extension assembly | [Architecture and contracts](architecture.md) | [Architecture and contracts](architecture-zh.md) |
| Link, channel integrators, authorization, sync, platform evidence | [Source integration](source-integration.md) | [Source integration](source-integration-zh.md) |
| Reference case: platform binding and synchronization development | [Channel development case](oura-integration-case.md) | [Channel development case](oura-integration-case-zh.md) |
| Public application operations, analysis, reports, shared assets | [Applications and reports](applications.md) | [Applications and reports](applications-zh.md) |
| Runtime paths, persistence, protection, recovery, deletion | [Runtime data and security](runtime-data.md) | [Runtime data and security](runtime-data-zh.md) |
| Environment, checks, tests, installation/demo validation | [Verification](verification.md) | [Verification](verification-zh.md) |
| Packaging, release, documentation conventions, commits/review | [Delivery and documentation](delivery.md) | [Delivery and documentation](delivery-zh.md) |

For example, a source mapping change starts with Source integration, follows the health-model reference for changed semantics, and adds Runtime data only if persistence/recovery changes. A documentation reorganization starts with Delivery and uses Verification's documentation checks.

Maintain each guide's two versions together and update this index plus both root AGENTS routes when boundaries change. This README is an English-only navigation page.
