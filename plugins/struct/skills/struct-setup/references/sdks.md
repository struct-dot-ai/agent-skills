# SDK Setup and Troubleshooting

Reference for `struct-setup`. Load for detailed Node.js, Python, or OpenTelemetry configuration and export troubleshooting.

## Node.js and TypeScript (`@struct-ai/sdk`)

Install with `npm install @struct-ai/sdk`. Check [Node setup and supported versions](https://docs.struct.ai/observability/instrumentation/typescript.md#supported-node-versions).

| Node.js | `struct.init()` & OTel factories | Whole-app preload (`register` / `start`) | Observations build-time | Observations load-time |
| --- | --- | --- | --- | --- |
| 18.19+ / 20.6+ | Yes | No | No | No |
| 22 | Yes | 22.22.3+ | 22.15+ | 22.22.3+ |
| 24 | Yes | 24.11.1+ (`start`: 24.13.1+) | Yes | 24.13.1+ |
| 26+ | Yes | Yes | Yes | Yes |

- **Single preload (recommended for plain unbundled Node):** `node --import @struct-ai/sdk/start app.mjs` (or `--require` for strict-mode CJS with only CJS deps) installs `register` (HTTP, `fetch`, `pg`, `redis`, Pino, runtime metrics), installs the load-time Observation transform, and calls `struct.init()` from env vars (`STRUCT_INGEST_KEY`, `OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES="deployment.environment.name=..."`). Preserve existing `OTEL_RESOURCE_ATTRIBUTES`. For custom ingest, set both `STRUCT_INGEST_URL` and `STRUCT_API_URL`. Do not call `struct.init()` again (it is ignored) or combine with individual preloads. Add a SIGTERM flush handler in Docker/Kubernetes ([shutdown guide](https://docs.struct.ai/observability/instrumentation/typescript.md#stop-your-app-without-losing-data)); avoid `process.exit()` before flushing.
- **Custom initialization or older SDK without `/start`:** Load individual preloads and initialize early with matching service and environment:
  ```bash
  node --import @struct-ai/sdk/register --import @struct-ai/sdk/observations \
    --import ./instrumentation.mjs server.js
  ```
  In `instrumentation.mjs`, call `struct.init({ ingestKey, serviceName, environment, endpoint, observationRedactAttributes })` and `await struct.ready`. For CommonJS targets, confirm files declare `'use strict'` before relying on load-time Observation guards.
- **Next.js 15+:** Keep `@struct-ai/sdk` external, wrap `next.config.ts` with `withStruct()` from `@struct-ai/sdk/next` (skipping the load-time Observation hook), wire `@vercel/otel` with Struct factories in `instrumentation.ts`, call `enableRequestFlush(process.env.STRUCT_NEXT_FLUSH)`, and call `struct.init()`.
- **Other bundled Node servers (esbuild, Vite/Rollup):** Keep `@struct-ai/sdk` external, prepare Observation targets at build time (with the SDK bundler plugin or `struct-sdk transform`, skipping the load-time Observation hook), and explicitly load initialization (`struct.init()` plus `--import @struct-ai/sdk/register` or your own OpenTelemetry providers with Struct factories) from the application entry point rather than Next.js's `instrumentation.ts`.
- **Existing OpenTelemetry (`NodeSDK`, `@vercel/otel`):** Keep your providers and add `structSpanProcessor()`, `structLogRecordProcessor()`, and `structMetricReader()` (supports `allow` filter). To enable live Observations, prepare targets with the `@struct-ai/sdk/observations` preload or a build-time transform and call `struct.init()` early for configuration polling; do not add `@struct-ai/sdk/register` or `@struct-ai/sdk/start`. Struct ignores `OTEL_EXPORTER_OTLP_*` and strips W3C `traceState` on export. If also calling `struct.init()`, disable `@opentelemetry/instrumentation-openai` (or `instrumentations: { openai: false }`) to avoid duplicate OpenAI spans.

## Python (`struct-sdk`)

Requires Python 3.10+ (Observations need CPython 3.12, 3.13, or 3.14.5+; no free-threaded builds or Windows native capture). See [Python setup](https://docs.struct.ai/observability/instrumentation/python.md).

- **Standard startup:** `pip install "struct-sdk[auto]"` plus needed AI extras, then call `struct.init(ingest_key=..., service_name=..., environment=...)` once early before framework/AI imports. For Django, set `DJANGO_SETTINGS_MODULE` before startup (or call `struct.init()` after it is set).
- **Forking workers (Gunicorn `--preload`, Celery prefork, RQ):** Never fork after `struct.start()` or non-deferred `struct.init()` (workers lose buffered telemetry on exit). Call `struct.init(..., defer_start=True)` before fork, `struct.start()` in each worker (`post_fork`, `worker_process_init`), and `struct.shutdown()` on worker exit.
- **Alongside Datadog (`ddtrace`):** Import `ddtrace.auto` before `struct.init()` (or put `opentelemetry-instrument` before `ddtrace-run` on `struct-sdk` 0.5.35+). With `DD_LOGS_OTEL_ENABLED` or `DD_METRICS_OTEL_ENABLED`, prefer a Collector or pass `copy_ddtrace_otel=True` only when no Collector is available.
- **Environment checker:** When `import struct_sdk` fails or Observations stay empty, run [`python/v3/struct-python-check.py`](https://docs.struct.ai/observability/instrumentation/python#check-versions-when-the-sdk-fails-to-import-or-observations-stay-empty) with the app's exact interpreter, SHA-256 verification, and `OTEL_PYTHON_DISTRO=none OTEL_PYTHON_CONFIGURATOR=none`. Never pin `struct-sdk-native` separately from `struct-sdk`.

## Export troubleshooting

Enable `DEBUG` logging on Python's `struct_sdk` logger, or set `STRUCT_SDK_LOG=1` (and an OTel `DiagConsoleLogger` for HTTP export status) in Node.js.

| HTTP status | Meaning | Action |
| --- | --- | --- |
| `202` | Batch accepted | Check `struct telemetry services --since 1h --json` |
| `401` | Invalid, expired, or revoked key | Verify `STRUCT_INGEST_KEY` and `telemetry:write` |
| `403` (config API) | Missing Observation read access | Verify `observations:read` and exact `service:environment` grant |
| `413` / `415` | Batch over 2 MiB or wrong content type | Send smaller batches; use `http/protobuf` or `http/json` |
| `502` / `503` | Transient server load | Exporters retry automatically |
