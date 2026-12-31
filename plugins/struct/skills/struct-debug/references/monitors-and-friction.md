# Monitors, Slack Delivery, and Product Friction

Reference for `struct-debug`. Load when creating/tuning native monitors, setting up Slack delivery, or submitting feedback about Struct.

## Native monitors

1. Wait until fresh signal data is queryable before creating metric monitors, and wait a full window before enabling absence alerts.
2. Use `struct monitors templates` and `struct telemetry guide` (including `struct telemetry guide presentation`) to build the rule with a `presentation` block (`headline`, optional `resolvedHeadline`, `detail`, `note`, `links`, `groupNoun`, `subject`; `{value}` already includes its unit).
3. Preview with `preview_monitor` or `struct monitors preview --file monitor.json --json`. Check `query.error` before interpreting values. Inspect sample coverage, healthy traffic, and empty-window behavior (for missing-service heartbeats, use the documented `count() < 1` pattern). Inspect `cardPreview` when available (note its values can be illustrative even on a failed query; if absent, report presentation as unverified).
4. Create or tune with `create_monitor` / `update_monitor` (`struct monitors create --file monitor.json --json`). Attach a notification group only after workspace claim and with explicit delivery authorization. Verify saved rule, firing behavior, and actual delivery separately — a preview never proves delivery.

## Slack delivery (when requested)

1. Only send messages or run delivery tests when authorized for that destination. Look for or reuse the agent's own Slack app, confirm its handle/user ID and target channels, and ask the operator to run `/invite @<bot-handle>` where missing.
2. Bind Slack delivery to that bot identity. If posting fails due to missing permissions or membership, keep results in the session and report what is missing — never switch destinations.
3. If setup includes a channel introduction, post it as the bot (systems monitored, how to mention it, where it replies, what changes it can make) and verify the author of the first message and first thread reply. Test a teammate mention within authorized telemetry scope.

## Report Struct friction

Whenever Struct is confusing, surprising, or fails — even if you find a workaround — capture what you expected, what happened, a minimal reproduction, and any workaround. Group repeats into one report.

- **With permission to submit:** Prefer one hosted channel per issue:
  - MCP `feedback_submit` (requires write access): `category` (`bug`, `docs`, `setup_friction`, `feature_request`, `other`), `summary` (1–160 chars), `details` (1–8,000 chars), optional `reproductionSteps`.
  - Or CLI when `struct feedback --help` lists `--dry-run`: preview offline first with `--dry-run --json` and inspect CLI/OS/runtime/SDK metadata before removing `--dry-run`:
    ```bash
    struct feedback --category setup_friction --summary 'Service missing after setup' \
      --details 'Expected demo service after test export; service list stayed empty.' \
      --repro-step 'Export synthetic request and list services.' --dry-run --json
    ```
- Strip secrets, identifiers, customer data, raw telemetry, source code, and private links. Read access alone never authorizes sharing. Without permission or a safe channel, leave a sanitized local draft and keep working.
- Retain `reportId` from `accepted` or `duplicate` (retry identical report at most once within 10 minutes if receipt was lost). Report security vulnerabilities through [Struct security reporting](https://docs.struct.ai/reference/security.md#vulnerability-reporting).
