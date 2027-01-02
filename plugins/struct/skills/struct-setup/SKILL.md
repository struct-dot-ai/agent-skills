---
name: struct-setup
description: Install Struct and instrument an application for dynamic observability. Use when setting up a Struct workspace, configuring the Struct CLI or MCP connection, setting STRUCT_MODE for custom or self-hosted endpoints, installing the Python or Node.js SDK, adding Struct to existing OpenTelemetry, scrubbing sensitive fields, or verifying that telemetry and Observations arrive.
---

# Struct Setup

Set up a Struct workspace, connect the CLI or MCP server, instrument an application with a Struct SDK or OpenTelemetry, and verify that real telemetry and live Observations work. Read `references/workspace-and-auth.md` for unclaimed trial setup, key scopes, and Cloud plans, and `references/sdks.md` for full SDK options, runtime matrices, and troubleshooting. Load a reference only when you need it.

## 1. Confirm target and access

- Identify the workspace, API origin, service, environment, repository, and running revision before creating anything or changing telemetry. Inspect existing instrumentation and deployment templates first.
- For a sandbox, staging, or self-hosted address, pass both `STRUCT_API_URL` and `STRUCT_MODE` to each CLI command. Use `STRUCT_MODE=cloud` for any Struct Cloud address (including staging) and `STRUCT_MODE=self-hosted` for a self-hosted server. CLI 7 refuses a custom address without a mode or matching saved profile. If `STRUCT_TOKEN` supplies the key, also set `STRUCT_TOKEN_MODE` and `STRUCT_TOKEN_ORIGIN` to the same mode and address. See the [CLI environment guide](https://docs.struct.ai/reference/cli-automation.md#environment).
- The bundled MCP server targets Struct Cloud (`https://api.struct.ai/mcp`). For another origin, use a matching configured client or the CLI (`npm install -g @struct-ai/cli@latest`). Verify CLI and MCP destinations independently (`struct --version`, `struct profile show` on CLI 7, `struct whoami --json` for a claimed login, `struct init --status --json` for a pending claim).
- Stop and report any workspace mismatch before sending data. Keep tokens, ingest keys, and saved CLI profiles out of chat, code, reports, and snapshots.

## 2. Provision workspace and ingest key

- Reuse an existing authorized workspace and ingest key when available. For a trial, prefer an isolated workspace and synthetic traffic; never send test alerts to production.
- For unclaimed trials, pre-claim key scope rules, or claim handoff, read [`references/workspace-and-auth.md`](references/workspace-and-auth.md).
- In a claimed workspace, prefer an admin-issued SDK key scoped to the exact service and environment (`struct keys api create --name <name> --preset sdk --grant <service>:<env>`), or `--preset telemetry-only` for OTLP-only exporters. Capture stdout straight into a secret store or env var; never print it.

## 3. Instrument the application

Inspect the language, runtime version, bundler/framework, and any existing OpenTelemetry or APM setup before editing code. Read [`references/sdks.md`](references/sdks.md) for version requirements, forking workers, Next.js, existing OTel, and troubleshooting.

- **Node.js / TypeScript (`@struct-ai/sdk`):** For a plain, unbundled Node app without existing OpenTelemetry or APM on Node 22.22.3+, 24.13.1+, or 26+, use the single combined preload after confirming `node -p "require.resolve('@struct-ai/sdk/start')"`. Preserve any existing `OTEL_RESOURCE_ATTRIBUTES` entries when setting or replacing `deployment.environment.name`:
  ```bash
  export OTEL_SERVICE_NAME=checkout-api
  OTEL_RESOURCE_ATTRIBUTES="$(printf '%s\n' "${OTEL_RESOURCE_ATTRIBUTES:-}" | awk -F, '{for (i=1; i<=NF; i++) if ($i != "" && $i !~ /^[[:space:]]*deployment\.environment\.name=/) a[++n]=$i} END {a[++n]="deployment.environment.name=development"; for (i=1; i<=n; i++) printf "%s%s", (i>1?",":""), a[i]}')" && export OTEL_RESOURCE_ATTRIBUTES
  node --import @struct-ai/sdk/start app.mjs
  ```
  Use `node --require @struct-ai/sdk/start app.cjs` for strict-mode CommonJS apps with only CommonJS dependencies. Do not also call `struct.init()` or load individual preloads. Use the individual preloads (`register` + `observations` + `instrumentation.mjs`) only when you need programmatic `struct.init()` options (such as `observationRedactAttributes`) or an older SDK without `/start`. For bundled apps (like Next.js `withStruct`), use a build-time transform; for existing OpenTelemetry, add `structSpanProcessor()`, `structLogRecordProcessor()`, and `structMetricReader()`, plus the `@struct-ai/sdk/observations` preload (or build-time transform) and early `struct.init()` for live Observations.
- **Python (`struct-sdk[auto]`):** Install with the project's package manager (`pip install "struct-sdk[auto]"` plus any needed AI extras) and call `struct.init(ingest_key=..., service_name=..., environment=...)` early before app imports. For forking servers (Gunicorn, Celery, RQ), use `defer_start=True` and call `struct.start()` in each worker. Observations require CPython 3.12, 3.13, or 3.14.5+ (no free-threaded builds).
- **Other languages or OTLP collectors:** Point OTLP/HTTP export at Struct. OpenTelemetry alone sends telemetry without live Observations.

## 4. Scrub sensitive data before export

- Keep AI prompt/response content capture off unless explicitly requested. Allowlist harmless scalars.
- **Python:** Use `redact_attributes` or `STRUCT_REDACT_ATTRIBUTES` for matching attribute names (does not scrub log bodies, span names, ordinary metric attributes, or other exporters). Verify ordinary metric labels separately; do not assume these settings remove sensitive labels.
- **Node.js:** Use `observationRedactAttributes` for Observation keys (via custom `instrumentation.mjs`) and OTel processors/metric views for ordinary signals. Filter unsafe log bodies at source.

## 5. Verify delivery and Observation readiness

1. Run one real operation carrying a safe marker and a synthetic value meant to be scrubbed. Allow for batch flush.
2. Check `struct telemetry services --since 1h --json` and run a bounded query to confirm the marker arrives, the synthetic sensitive value is absent, and every expected signal (`traces`, `logs`, `metrics`) arrives once without breaking existing exporters.
3. Verify HTTP traces and Observation readiness separately: check that the target function is guarded/supported, the SDK polls cleanly, and `struct observations verify <scope-id> --since 15m --json` succeeds on an authorized test capture.
4. Save lasting startup and env changes in deployment templates or IaC, and report anything left unverified (such as a pending workspace claim).

Next steps: use **`struct-debug`** to query existing logs, traces, and metrics, review observability health, investigate live issues, or add runtime Observations. If you hit confusing docs or setup friction, report it with `feedback_submit` or `struct feedback --dry-run --json` (sanitized, with permission).
