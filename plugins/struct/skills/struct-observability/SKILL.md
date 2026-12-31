---
name: struct-observability
description: Deprecated pointer skill for Struct dynamic observability. Kept through 0.6 for compatibility and routes to struct-setup, struct-debug, and struct-query. Prefer those task-specific skills directly.
---

# Struct Observability (Deprecated)

This skill is deprecated in Struct plugin 0.6.0 and will be removed in a later release. Load the matching task-specific skill instead:

| Task | Skill |
| --- | --- |
| Install Struct, configure CLI/MCP or `STRUCT_MODE`, instrument Python/Node/OTel apps, scrub fields, or verify data arrives | **`struct-setup`** |
| Investigate a live issue or alert, add or change logs, traces, or metrics at runtime with Observations, or cover a merged PR | **`struct-debug`** |
| Query existing logs, traces, and metrics, inspect spans or log rows, review observability health, or check telemetry usage | **`struct-query`** |

Do not stay on this pointer. Open the skill for the current task and follow its workflow.
