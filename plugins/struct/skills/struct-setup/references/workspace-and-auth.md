# Workspace, Authentication, and Plans

Reference for `struct-setup`. Load when onboarding an unclaimed trial, managing ingest keys, or checking workspace pause/plan limits.

## Unclaimed trial workflow

1. Check existing logins with `struct orgs list`, `struct whoami --json`, or `struct init --status --json`. Use `struct orgs switch <workspace>` when authorized. `STRUCT_TOKEN` overrides saved logins.
2. Create an isolated trial workspace with `struct init --name "<workspace>" --no-wait --json`. Record the workspace ID and deadlines. Resume the same pending workspace on retry; use `--new` only for a deliberately separate workspace. Check activation separately.
3. While active and activated, you can provision a trial ingest key, test the SDK, query telemetry, add and verify authorized Observations, and test native monitors without outbound delivery. If signup is rate limited, respect the retry window.
4. Use the saved CLI login or an MCP host backed by the temporary bearer token from a secret store. Interactive MCP OAuth requires a claimed member. If a server returns `workspace_unclaimed`, prepare SIL locally and defer only blocked steps (integrations, outbound delivery, archiving empty scopes, and Struct Agent features wait for claim).
5. For handoff, run `struct init --no-browser --json` separately in the same environment and privately relay the workspace, authorization URL, and user code from `waiting_for_human`. Never share the claim token. After claim, verify `claimed` and `loggedIn` via `struct init --status --json` and `struct whoami --json`, then reauthorize MCP separately. See [Quickstart](https://docs.struct.ai/quickstart.md) and [CLI auth](https://docs.struct.ai/reference/cli-auth.md).
6. A paused unclaimed workspace retains configuration and history, but ingest keys expire and queries/setup pause until claimed. Online SDKs drop capture on the next poll; offline processes can retain the last baseline. Recheck keys, polling, and fresh data after claim.

## Ingest key scopes

- **Claimed workspace (preferred):** Ask a workspace admin (or run with admin auth) to create a service-scoped key with shell tracing off, matching the `--grant` pair to the service and environment the application reports:
  ```bash
  STRUCT_INGEST_KEY="$(struct keys api create --name checkout-prod --preset sdk --grant checkout-api:production)" && export STRUCT_INGEST_KEY
  ```
  For OTLP exporters or collectors without Observations, use `--preset telemetry-only`. On older CLIs without presets, use `struct keys ingest create --name <name> --grant <service>:<env>`.
- **Unclaimed trial:** Use `struct keys ingest create --name <service>` **without `--grant`**. Temporary logins can only create keys that read Observation configuration for all services and environments in that workspace. Use this only in an isolated trial; if narrower scope is required, wait for admin claim.
- See the [key setup guide](https://docs.struct.ai/observability/instrumentation.md#create-an-ingest-key).

## Cloud plans and upgrades

Keep onboarding focused on the application. Discuss plans only when relevant or if ingestion stops.

- Before recommending an upgrade, check activation, claim deadlines, key permissions, and workspace caps (`struct telemetry usage` or `get_telemetry_usage` as admin). An unclaimed trial can pause before reaching the Free allowance.
- **Struct Cloud telemetry:** Free includes 10 GB/month; Team includes 100 GB for $40/month, then $0.40 per started GB. Compare with [pricing](https://struct.ai/#pricing) and share [Struct plans](https://app.struct.ai/settings?tab=plan&change=observability) only when helpful.
- **Struct Agent:** Optional add-on for managed investigations ([Struct Agent plans](https://app.struct.ai/settings?tab=plan&change=agent)). Telemetry upgrades do not change agent credits. Never purchase or change billing through this plugin.
