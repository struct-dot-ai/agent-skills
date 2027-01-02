# Struct

Struct is a dynamic observability platform. Use your coding agent to set up Struct SDKs, query logs, metrics and traces, investigate live issues, and add runtime telemetry without redeploying. This plugin pairs the Struct Cloud MCP server with task-specific Struct skills:

- **`struct-setup`** — install Struct, configure CLI/MCP and `STRUCT_MODE`, instrument Python, Node.js, or OpenTelemetry apps, and verify data arrives.
- **`struct-debug`** — investigate live issues and alerts, add or change logs, traces, and metrics at runtime with Observations, and cover merged PRs with monitors.
- **`struct-query`** — run read-only Struct QL queries over existing logs, traces, and metrics, inspect spans or log records, and review observability health.
- **`struct-observability`** *(deprecated)* — compatibility pointer kept through `0.6.x` (removal planned for `0.7.0`) that routes to the three skills above.

It uses your authorized Struct workspace. Installing the plugin does not install an SDK in your application.

Published by VillageAI Inc. under the [MIT License](LICENSE). For a new trial, follow the [quickstart](https://docs.struct.ai/quickstart). On supported servers the agent can verify live Observations with temporary access while you claim the workspace.

## Install from an extracted marketplace

For Claude Code, run `claude plugin marketplace add "$PWD"` from the directory containing this README, then `claude plugin install struct@struct-marketplace`. For Codex, run `codex plugin marketplace add "$PWD"` and `codex plugin add struct@struct-marketplace`. Keep the directory available.

## Install from GitHub

These commands use the default branch of [struct-dot-ai/agent-skills](https://github.com/struct-dot-ai/agent-skills). Choose either the local or GitHub installation.

In Claude Code, run these commands in a session.

```text
/plugin marketplace add struct-dot-ai/agent-skills
/plugin install struct@struct-marketplace
```

For Codex with plugin support, run these commands in a terminal.

```bash
codex plugin marketplace add struct-dot-ai/agent-skills
codex plugin add struct@struct-marketplace
```

## Cursor and other agents

For Cursor, copy the skill directories from [`plugins/struct/skills`](plugins/struct/skills) (`struct-setup`, `struct-debug`, `struct-query`, and optionally `struct-observability`) into `.cursor/skills/` in your project and [connect Struct MCP](https://docs.struct.ai/mcp/connect). Other Agent Skills clients can use their documented skill directory. The [release downloads](https://github.com/struct-dot-ai/agent-skills/releases) are for agents that accept a portable ZIP.

If you already use Struct MCP or have a custom endpoint, install only the skills and reuse your connection. The bundled server connects to `https://api.struct.ai/mcp`. A CLI login and an MCP sign-in are separate. Choose the intended workspace and start with read access.

## Try a read-only check

Open a new session and ask the agent to use `struct-query` or `struct-debug`.

> Use struct-query to inspect checkout latency in staging over the last 30 minutes, then use struct-debug to suggest one Observation for any missing evidence. Make no changes.

Check that the agent can read a known service or monitor. Before adding an Observation, check the deployed SDK, exact target, data sensitivity and expected volume. Saving drafts, running live previews and publishing require write access. A preview installs temporary counters. Keep useful low-cost signals as baselines so the next incident leaves evidence. Reserve expiring overlays for one-off questions. See [Observations](https://docs.struct.ai/observability/observations/overview) and the [setup guide](https://docs.struct.ai/quickstart).

[Support](https://docs.struct.ai/help/troubleshooting) · [Privacy](https://struct.ai/privacy-policy) · [Terms](https://struct.ai/terms-of-use)

## Plans

Use [Struct plans](https://app.struct.ai/settings?tab=plan&change=observability) for higher telemetry volume (or [Struct Agent plans](https://app.struct.ai/settings?tab=plan&change=agent) for optional managed investigations). A workspace admin can review plans in the web app. The plugin cannot purchase subscriptions.

## Report friction

The skills prompt agents to flag unexpected behavior, confusing instructions and extra setup steps even when they find a workaround. With permission to share a report, the agent can use the hosted `feedback_submit` MCP tool or `struct feedback` when available. Check the tool list or `struct feedback --help`. If help lists `--dry-run`, preview the report offline with `--dry-run --json` and check the included environment metadata. On older versions without preview support, keep the draft local. Keep credentials, customer data and private code out of reports.

Without permission or an available tool, the agent can leave a sanitized draft and continue working. You can also use [Struct Help](https://struct.ai/help).

## Python environment checker

[`python/v3/struct-python-check.py`](python/v3/struct-python-check.py) checks a Python environment for
mismatched `struct-sdk`, `struct-sdk-native` and OpenTelemetry versions, even when
`import struct_sdk` fails. It is one standard-library file for Python 3.8 or later. The checker makes
no network call and can't stop code that Python itself runs at startup, before any script. By
default its output shows only the kind of `STRUCT_INGEST_KEY`, never its value, and no payload, file
path or error text: it reports each error by its type and a category, such as `missing_name` or
`native_load_failed`. It does show installed package names and versions as their metadata records
them (local labels included) and the service name and environment, so review the whole output before
you share it. Add `--include-error-text` to see the error text on your own machine; it may contain
file paths, names or keys. Run it with the application's own interpreter:

```bash
curl -fsSLo struct-python-check.py https://raw.githubusercontent.com/struct-dot-ai/agent-skills/main/python/v3/struct-python-check.py
echo "74b909d037af6725106e02f8aba1c020cd151cbb55451f61d1691ee87d5133ad  struct-python-check.py" | sha256sum -c - && OTEL_PYTHON_DISTRO=none OTEL_PYTHON_CONFIGURATOR=none uv run python struct-python-check.py
```

On macOS, use `shasum -a 256 -c -` in place of `sha256sum -c -`. Instead of `uv run python`, use the interpreter the application runs with: `poetry run python`, `.venv/bin/python`, or `python` inside the container. Because of `&&`, the checker runs only if the checksum matches. The two `OTEL_PYTHON_*=none` settings keep OpenTelemetry's `auto_instrumentation` hook from starting an SDK, whether Python loads it through `PYTHONPATH` (as the OpenTelemetry Operator sets it) or through a startup hook installed in site-packages. Python runs startup hooks before any script.

Compare the checksum with the value in
[Struct's Python SDK docs](https://docs.struct.ai/observability/instrumentation/python#check-versions-when-the-sdk-fails-to-import-or-observations-stay-empty),
which also explain each verdict and the options (`--reported`, `--service-telemetry`, `--json`,
`--metadata-only`, `--include-error-text`; `--help` lists them). The exit status is 0 only when the environment is ready.

Struct tests this file before publishing it here unchanged; report problems at
https://struct.ai/help. A published version never changes: `python/v1/` and `python/v2/` stay as published, so a
command that names its URL and SHA-256 keeps working, and each new version gets its own directory.
