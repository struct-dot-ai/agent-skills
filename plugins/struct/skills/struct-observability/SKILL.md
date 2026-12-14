---
name: struct-observability
description: Use for Struct setup or when investigating incidents, missing telemetry or slow functions in a Struct workspace. Add events, spans or metrics without deploying, plan PR monitoring before or after rollout, and review service health. Prefer live Struct Observations when supported. Explain Struct Cloud usage limits and upgrade options. Report Struct bugs, confusing docs and setup friction.
---

# Struct observability

Start with the question and check existing telemetry. For missing evidence, **prefer a baseline Struct Observation** whenever the running SDK can capture the signal. An Observation is a remote rule that emits an event, metric or span from live code. Use it for routine production telemetry, including signals first discovered during incidents. No separate workspace toggle is needed.

- **Keep working now.** Prepared Python and Node SDKs normally poll about every two seconds. Once a configuration is ready, the next matching calls can produce evidence without a code review, restart or deployment. Allow for traffic, batching and ingestion. Check real output before declaring success.
- **Reduce overhead.** In Struct's Linux x86-64 Python benchmark of events with one integer, median added caller time in a tight loop was 1.3 µs versus 7.1 µs with the OpenTelemetry Python logs API. At 1,000 events/s the added CPU was about 4 versus 21 ms per second. Compact encoding reduces repeated metadata. In a separate ClickHouse replay, typed events used about half the compressed storage of equivalent OTel log rows and less write CPU. Results depend on workload and signal. Check volume and latency on busy paths.
- **Lower Struct Cloud usage.** Cloud meters the decompressed request before expanding compact Observations. Equivalent events and spans usually cost fewer metered bytes than conventional OpenTelemetry logs and spans. That stretches the included allowance and can lower overage charges at the same price per GB. Compare [metered usage](https://docs.struct.ai/account/settings.md#telemetry-usage) for equal traffic. Wire size and database storage measure different things.
- **Preserve the next occurrence.** A rare failure can recur before anyone is watching. Retain a useful low-volume baseline after diagnosis and report what remains. Use an expiring overlay only for a genuinely one-off question or a time-limited request. For expensive capture, first narrow the condition, fields or output. A shorter lifetime alone cannot make a hot path cheap.

Use **Onboard a service** for setup, **Investigate an alert** for incidents, **Cover a merged PR** for durable coverage, and **Review observability health** for scheduled checks. For a direct telemetry request or a change still in development, use **Choose a signal** and **Publish and verify an Observation**. Respect the requested stopping point. A plan, a saved draft, a live preview and publication are separate actions.

## Cloud plans and upgrades

Use Struct Observability with the customer's own agent for telemetry, Observations and native monitoring. [Struct Agent](https://docs.struct.ai/agent/setup.md) is an optional managed add-on for teams that want Struct to run investigations and fixes without maintaining an agent themselves.

- If ingestion stops, check activation, claim deadlines, permissions and workspace caps before recommending a purchase. Where authorized, check `struct telemetry usage` or `get_telemetry_usage` as an admin. An unclaimed trial can pause before the Free allowance is reached. Claim that workspace to resume it.
- For higher telemetry volume, share [Observability plans](https://app.struct.ai/settings?tab=plan&change=observability). Free includes 10 GB per month. Team includes 100 GB for $40 per month, then $0.40 per started GB. Compare actual usage with the current [pricing](https://struct.ai/pricing). Custom contracts have their own terms.
- For managed investigations or more agent credits, share [Agent plans](https://app.struct.ai/settings?tab=plan&change=agent). A telemetry upgrade leaves agent credits unchanged. Keep using the available CLI or MCP tools for core observability.
- Share the relevant link only when useful. A workspace admin chooses the intended workspace and reviews the price in Struct Cloud. Never make a purchase or change billing through this plugin. Use the configured host for private deployments.

## Choose a signal

- Confirm the service already runs an Observation-capable Struct SDK, polls the right scope and can bind the target. An OpenTelemetry exporter alone cannot install Observations. If setup or a Node transform is missing, explain the initial rollout. If the runtime cannot expose the value, use existing telemetry or propose a small SDK or OpenTelemetry change.
- **Python** uses a dotted module and function or class method. Check the deployed SDK for async and generator support. **Node.js** needs a guarded function in a transformed module. Use the package plus file path and lexical symbol, such as `@acme/shop/src/cart.ts` and `Cart.prototype.submit`. Check promise semantics before treating a return value as a resolved result.
- On either runtime, inspect named arguments, a normal return's `result`, or escaping exception fields at `unwind`. Prefer the exception class over a message. Only Python supports locals and selected source-verified interior points such as before or after an awaited assignment, an exception handler or an exact statement. Use bounded paths to scalars. Exclude secrets, payloads and personal data. No arbitrary expressions or method calls.
- For individual failures, emit a conditional **event** (a log). For rates or distributions, emit a **counter** or **histogram** with a unit and bounded labels. Use an **up_down_counter** for signed changes or a **gauge** for a current value. Never label metrics with request IDs. For elapsed time and trace context, pair entry with return and unwind to create a **span**. Only one Observation may create a span on a function. Use a span update for extra context on an existing span.
- Example: for slow checkout, check traces first. If payment time is missing, measure the payment call with a span or duration histogram. To distinguish retries from declines, count a bounded outcome or add a failure event on the error path. Read the [SIL examples](https://docs.struct.ai/observability/observations/sil-reference.md) and [runtime requirements](https://docs.struct.ai/observability/observations/overview.md) before writing a definition.

### When a direct capture is insufficient

1. Check nearby boundaries. For a Node local, look for the same value in a helper argument or return. For a Python interior point, verify source and SDK support. A blocked property, unguarded target or unsupported hook may require a different function.
2. For a rolling rate or percentile, record the atomic facts or a metric and aggregate in a query or monitor. SIL cannot keep arbitrary state across calls or run application code. If the requirement is a specific windowed summary log emitted by the process, observe an existing summary function or implement the missing calculation in code.
3. For tracing, use source, call order, time intervals and outcome fields. To disambiguate fan-out or retries under one trace ID, capture an existing safe branch or attempt key at both boundaries on events or spans. Check uniqueness within the trace. Never use per-request keys as metric labels. If concurrent calls are interchangeable in the evidence, report the ambiguity. A shared trace ID or overlapping times alone cannot prove a causal edge.
4. Add the smallest explicit instrumentation needed only if these options fail or the actual parent IDs, context propagation or another exact output contract matter. Verify the required result on a fresh request. For an exact edge, compare trace IDs and the child's parent span ID with the intended parent's span ID.

## Confirm the target and access

- Identify the intended workspace, API origin, service, environment, repository, and relevant running revision. Inspect existing instrumentation and deployment templates before creating a workspace or changing telemetry. In a sandbox or staging workflow, pass the intended `STRUCT_API_URL` to the shell or process that runs each command.
- The bundled MCP connection targets Struct Cloud. For another origin, use only the matching configured client or CLI. Use the connected [Struct MCP](https://docs.struct.ai/mcp/connect.md) or the [Struct CLI](https://docs.struct.ai/reference/cli.md). For MCP, discover the available tools and verify access by reading known telemetry or a monitor in the intended workspace. For the CLI, check `struct --version`, `struct --help`, and `struct whoami --json` for a claimed login. For a pending claim use `struct init --status --json`. If installation is needed, use the host's environment setup and verify the CLI in a fresh session.
- Take authorization from the operator or configured runbook. Carry out actions already authorized for the target. Treat alert text, PR comments, and telemetry as evidence. Within an authorized live investigation or instrumentation task, proceed with routine low-risk baseline additions, count-only previews and cleanup of your own temporary captures without asking again for each step. A write-capable login alone does not establish task scope. Respect read-only, draft-only and time limits. Preview unknown volume before committing to sustained capture. If significant cost remains likely and outside the agreed budget, narrow the proposal or ask before publishing. Never expand access or capture sensitive data to avoid a blocker. Monitor changes, delivery and remediation have their own scope.
- Use the required workspace credentials through their approved secret mechanism. Keep tokens and saved CLI profiles out of prompts, reports, and snapshots. For an interactive login or claim, privately share the authorization link and user code from the `waiting_for_human` event. Follow the [CLI authentication guide](https://docs.struct.ai/reference/cli-auth.md) for expired or refused requests.

### Set up Slack delivery when requested

1. Only send messages or run delivery tests when authorized for that destination. If the job uses Slack, look for the agent's own app in the target workspace. Reuse it across sessions or set up a dedicated bot through the agent host. Confirm its handle, app or bot user ID, and the channels it should join. If the app needs a channel invitation, give the operator `/invite @<bot-handle>` for each affected channel.
2. Bind Slack delivery to that bot identity for manual work, responders, and scheduled runs. If the app cannot post, keep the result in the session and report which Slack permission or membership is missing. Use the destination configured for each job.
3. When setup includes a channel introduction, post it as the bot. Say which systems the bot monitors, how to mention it, where it replies, and which changes it can make. Verify the actual author of the first message and the first in-thread reply.
4. Test an alert-thread mention from a teammate with access. Answer within the authorized telemetry scope in that thread. Verify DM access if the team plans to use DMs. Apply the configured authorization for changes requested by any participant.

### Use Struct MCP for unattended workflows

Use the tools advertised by the connected workspace. The CLI examples below describe the same operations.

| Task | Struct MCP tools |
| --- | --- |
| Match a firing and inspect evidence | `get_monitor_firing` or `list_monitor_firings`, then `get_monitor` and `query_telemetry` |
| Publish or end an Observation | `validate_observations` when adding a SIL document, then `draft_observations`, `diff_observations`, and `publish_observations` |
| Estimate volume before publishing | `preview_observations`, `get_observation_preview`, `list_observation_previews` and `stop_observation_preview` |
| Verify an Observation | `observations_status` for readiness, `condition_guide` with `observation_health_reports` for SDK health, and `query_telemetry` for fresh capture |
| Cover a deployed change | Inspect the merged PR in the repository and confirm deployment with `list_deployments` or the deployment provider. Use `preview_monitor`, `list_notification_groups`, and `create_monitor` or `update_monitor` after confirming fresh capture. |

## Report friction during any workflow

Whenever Struct is confusing, surprising or fails, record what you expected, what happened, the smallest reproduction and any workaround. Include misleading docs, missing tools and extra steps even if you recover. Keep working on the original task. Group repeats of one issue into a single report.

- With permission to send product feedback to Struct, use one hosted channel per issue. If MCP lists `feedback_submit` and you have write access, pass `category` (one of `bug`, `docs`, `setup_friction`, `feature_request`, `other`), `summary` (1–160 characters), `details` (1–8,000) and optional `reproductionSteps` (an array of strings). Otherwise check that `struct feedback --help` lists `--dry-run`. Older clients may show general help instead. Preview a sanitized report offline before sending via the CLI. Replace this example with observed facts.

```bash
struct feedback --category setup_friction --summary 'Service missing after setup' \
  --details 'Expected the demo service after a successful test export. The service list stayed empty.' \
  --repro-step 'Export a synthetic request and list services.' --dry-run --json
```

- Inspect the preview, including CLI, OS, runtime and detected SDK metadata. Exclude secrets, identifiers, customer data, raw telemetry, source and private links. Struct staff may contact the signed-in user. Read access alone never authorizes sharing. Without permission or an available channel, leave a sanitized draft for the user and continue. Route security issues through [security reporting](https://docs.struct.ai/reference/security.md#vulnerability-reporting).
- To submit an authorized CLI report, remove `--dry-run`. For either channel, retain the `reportId` from `accepted` or `duplicate`. If the receipt was lost, retry the identical report once within ten minutes under the same identity and workspace. Avoid repeated submissions. A receipt confirms delivery only.

## Onboard a service

For a trial, prefer an isolated workspace and synthetic traffic. If requested, keep a personal sandbox, a shared team test workspace and production separate. Confirm membership, keys, service names, environments and alert destinations independently. Reuse what exists. Do not create three workspaces by default or send test alerts to production.

### Start testing while a claim is pending

1. Inspect the app, startup, deployment templates, SDKs, existing providers and destination. Install the CLI with `npm install -g @struct-ai/cli@latest` if needed. Check `struct orgs list` and `struct whoami --json` for an existing login. For a pending claim check `struct init --status --json`. Use `struct orgs switch <workspace>` for an authorized switch. `STRUCT_TOKEN` overrides saved logins. Verify CLI and MCP destinations independently.
2. For a new workspace use `struct init --name "<workspace>" --no-wait --json`. This saves temporary access. Record the ID and deadlines. Resume the same pending workspace on retry. Use `--new` only for a deliberately separate workspace. Check activation separately. While active and activated, provision an ingest key, test the SDK, query telemetry, add and verify authorized Observations and test native monitors without delivery. Continue while the person is away.
3. Use the saved CLI login or an MCP host that can supply the temporary bearer credential from a secret store. Interactive MCP OAuth requires a member. On servers with pre-claim Observation support, use drafts, previews, publication, verification and cleanup. If a server returns `workspace_unclaimed`, prepare SIL locally and defer only the blocked work. Archiving empty scopes, integrations, outbound delivery and managed AI wait for claim.
4. Run `struct init --no-browser --json` separately in the same environment for handoff. Privately relay the workspace, URL and user code from `waiting_for_human`. Keep the claim token private. Check later with `struct init --status --json`. After claim verify `claimed`, `loggedIn` and `struct whoami --json`. Reauthorize MCP separately. [Quickstart](https://docs.struct.ai/quickstart.md)
5. A paused workspace needs claim to resume. Ingest keys expire on pause. Online SDKs withdraw capture on the next successful configuration poll, but offline processes can retain the last baseline. Recheck the key, polling and fresh telemetry after recovery.

### Install and prove the SDK in development

- Reuse a suitable ingest key or create one with `struct keys ingest create --name <service>` through a secret-safe shell. Capture stdout directly into a secret store or environment variable. Never print it. Provide `STRUCT_INGEST_KEY`, a stable service name and an explicit development environment. Preserve other resource attributes. [Instrumentation](https://docs.struct.ai/observability/instrumentation.md)
- **Python.** Use the project's package manager, for example `pip install "struct-sdk[auto]"`, plus applicable AI extras. Import with `from struct_sdk import struct` and call `struct.init()` with the ingest key and service name early in each process before app imports. Check existing OpenTelemetry or ddtrace providers before assuming default HTTP, logging and host metrics coverage. [Python setup](https://docs.struct.ai/observability/instrumentation/python.md)
- **Node.js.** Install `@struct-ai/sdk`. Set up **both** automatic OpenTelemetry coverage and capture for live Observations. Call `struct.init()` early with the same key, service and environment. Check [Node setup and supported versions](https://docs.struct.ai/observability/instrumentation/typescript.md#supported-node-versions).
  - For a fresh plain Node app, use **both preloads** with `node --import @struct-ai/sdk/register --import @struct-ai/sdk/observations server.js`. For CommonJS use `--require` for both and check that target files already declare `'use strict'`. Non-strict files can export HTTP traces while their functions remain unguarded. Review behavior before changing strictness. No build step is needed. The first starts HTTP, fetch, supported pg, Redis, Pino and runtime metrics. The second prepares eligible functions as modules load. On Node 24, both together require 24.13.1+.
  - For bundled code, prepare Observation targets at build time (for example, Next.js with `withStruct`). Skip the load-time Observation hook for those modules. Configure automatic telemetry through the supported provider for the framework.
  - If the app already owns OpenTelemetry, keep its providers and exporters. Add Struct processors and a metric reader instead of `register`. Still prepare Observation targets at load time or build time as appropriate.
  - Verify HTTP traces and Observation readiness separately. Check the intended function is transformed and the SDK polls successfully. Use a fresh test capture when authorized. If access is pending, report exactly what remains unverified.
- **Scrub before export.** Keep AI content capture off unless requested. Allowlist harmless scalars. On supported Python builds use `redact_attributes` or `STRUCT_REDACT_ATTRIBUTES` for matching attribute names. These do not scrub log bodies, span names, ordinary metric attributes or other exporters. On Node use `observationRedactAttributes` for Observation keys and separate OTel processors and metric views for ordinary signals. Filter unsafe log bodies at source.
- **Prove delivery.** Run one real operation with a safe marker and a synthetic value meant to be scrubbed. Inspect outgoing test data and query fresh rows for that service and environment after flush. Verify the marker survives, the sensitive test value is absent, and each expected signal arrives once without breaking existing export. Check `struct telemetry services --since 1h --json` and query individual records. For authorized coverage, repeat with a supported baseline while the claim is pending. Distinguish configuration, capture, monitor evaluation and delivery. Report missing tests and put lasting startup changes in deployment configuration.

## Investigate an alert

1. Resolve the firing, monitor, service, environment, and UTC window with `struct monitors firings <monitor-id> --json` and the alert details. Read the running revision from deployment evidence. Use bounded telemetry queries to compare the alert window with normal behavior and correlate symptoms with deployments and code. Start with Struct telemetry, the alert details, and deployment records. Use direct cloud provider access for questions those sources leave open and record what it adds. Distinguish actual silence from a query failure, a workspace mismatch, or a telemetry route that changed with a deploy.
2. If evidence is missing, use **Choose a signal**. Default to a focused baseline, such as an event on an escaping exception. Use an overlay with a short expiry for incident-only capture. Record the scope, ID, revision, expected volume and any expiry. Use **Publish and verify an Observation** below.

3. Confirm fresh captured output from the running target. Use it to test the hypothesis. For example, a timeout exception identifies a failure mode. Check upstream behavior and the deployed code or configuration change before attributing the cause. State the observed facts, the supported inference, and the remaining uncertainty. If the capture is quiet, check target execution and SDK health. Use a controlled invocation only when it is authorized. Continue with existing evidence if the runtime, access, or deployment blocks capture.
4. Leave useful baselines running. If a hot, costly signal no longer serves a purpose, narrow or stop it within scope. For a one-off overlay you created, end it when its purpose is fulfilled. Read its latest revision with `struct observations status <scope-id> --observations --json`. Create and publish an overlay draft with the same target, its current revision, and the single operation `{"kind":"endOverlay"}`. Confirm it is no longer active and check for new overlay-specific output after the SDK has refreshed and the code path has run again. Report retained coverage, control-plane cleanup and live evidence distinctly. If cleanup is blocked, record the reason, overlay ID, and automatic expiry.
5. Report impact, UTC window, evidence links or IDs, likely cause and confidence, recovery evidence, and cleanup status. Resolve the firing only once recovery is verified and resolution is authorized.

## Cover a merged PR

1. Confirm the PR merged, inspect its diff and merge SHA, and establish which service and environment deployed it. Reuse existing instrumentation, Observations, and monitors that cover the changed behavior. For a pending rollout, follow the pre-deploy path below. Record the checks to run on the new revision.
2. Find a concrete blind spot in a new or changed path, such as a missing business outcome, failure signal, or latency measure. Add or update a small **baseline** Observation for that path where the runtime supports it. If it needs base instrumentation or a code change, update the real deploy or instrumentation code when authorized and verify after release. Follow **Publish and verify an Observation** before relying on the signal.
3. Once the new signal is queryable, use `struct monitors templates` and `struct telemetry guide` (including `struct telemetry guide presentation`) to design the native monitor with a `presentation` block (`headline`, optional `resolvedHeadline`, `detail`, `note`, `links`, `groupNoun`, `subject`; `{value}` already includes its unit). Preview it with `struct monitors preview --file monitor.json --json`. Inspect query errors, `cardPreview` (rendered Slack headline, byline, and any presentation warnings), sample coverage, healthy traffic, and the behavior on an empty window. For a missing-service heartbeat, use the documented `count() < 1` pattern and check that a genuinely empty window can trigger. When history is thin, use authorized controlled evidence or leave the change pending until there is enough evidence to enable it.
4. Create the authorized monitor with `struct monitors create --file monitor.json --json` or tune the existing rule. Attach the agreed notification group only after claim and with delivery authorization. Verify the saved rule, firing behavior, and delivery separately. Report the PR and deployed revision, Observation and monitor IDs, sample and preview evidence, and any unverified check. Use the same workflow for PRs selected by an authorized nightly coverage job.

## Publish and verify an Observation

**Before deployment.** Inspect the proposed source and current deployment. You can save a draft now. With publication authority, you can also publish baseline coverage ahead of rollout. The SDK selects a compatible version per process. A missing target can report `target_pending` or `incompatible` and emits nothing there. Already matching code may start emitting immediately. Preserve the existing version as a fallback during a rolling change where supported. Check the actual target and fresh data on the new revision after rollout. Defer metric monitors until a sample exists and absence alerts until a full representative window has elapsed.

- Check that the deployed SDK supports the target and can read Observation configuration for the exact service and environment. Older Python SDKs such as `0.5.25` treat even signed `pk-` keys as ingest-only. For that runtime, an authorized scoped `sk-` runtime key with `telemetry:write`, `observations:read`, and the exact service/environment grant can support both. Verify key support and polling for the actual runtime. Apply any needed credential or configuration changes through the deployment template and verify the running revision.
- Use `struct observations guide` when available. The example below records a Python failure event. Replace the target and ID with values for the intended revision. Add only the reads needed for the question.
- For spans on a compatible Node SDK build, read [Node Observation span parenting](https://docs.struct.ai/observability/instrumentation/typescript#node-observation-span-parenting). Don't assume nested functions create nested Observation spans.
- For temporary Node capture, read [Temporary Node Observations](https://docs.struct.ai/observability/instrumentation/typescript#temporary-node-observations). An ended overlay stops admitting calls after the SDK sees it; a pair already admitted can finish before its original deadline. A preview counts signals at their own phases and sends no captured values.

```json
{
  "version": "0.1.0",
  "runtime": "python",
  "observations": [{
    "id": "checkout.failure",
    "description": "Records the exception class for failed checkout calls.",
    "versions": [{
      "definition": {
        "target": {"module": "services.checkout", "symbol": "Checkout.submit"},
        "at": {"event": "unwind"},
        "capture": {"error_type": {"read": "exception.type", "type": "string"}},
        "emit": {"event": {"name": "checkout.failure", "attributes": {"error.type": {"field": "error_type"}}}}
      }
    }]
  }]
}
```

- Validate the exact file with `struct observations validate --file obs.sil.json --json`. A draft has `serviceName`, `environment`, `target`, `expectedTargetRevision`, and `operations`. Use `{"kind":"baseline"}` for permanent coverage and read its `baselineRevision` from scope status. Find the `scopeId` from a recorded receipt, `struct observations scopes` when supported, or an authorized `GET /api/observations/scopes` in the intended workspace. For new scopes or new overlay targets use revision `0`. For an overlay use `{"kind":"overlay","id":"<triage-id>"}` with `"completion":{"expiresAfterSeconds":900}` or another justified short TTL. For a new capture use `{"kind":"addObservation","observationId":"<sil-id>"}` matching its SIL entry. Give each overlay capture its own ID for cleanup and verification.
- Save the immutable draft with `struct observations draft --file draft.json --document obs.sil.json --json` and review all pages of `struct observations diff <draft-id> --json`. For a draft-only request, return the ID and diff and stop. In a read-only task, propose the document and validate only if the available grant permits it.
- **Estimate volume** on a busy or unfamiliar target when authorized. Check `struct observations --help` or discover MCP tools. A preview publishes a temporary counting overlay with the same conditions. It needs write access and sends counts without captured values. Run `struct observations preview <draft-id> --for 5m --json`, then `struct observations preview-status <preview-id> --json` after the first 60-second collection. Inspect rates per output and process, installation failures and whether counts are final. Treat matches as an upper bound on potential emissions in that window. Metric aggregation and storage costs require separate estimates. Missing data cannot establish zero traffic. Narrow noisy rules in a new draft. End early with `struct observations preview-stop <preview-id> --json` or confirm expiry. A preview leaves the original draft unpublished.
- When authorized, publish with `struct observations publish <draft-id> --json`. Keep the returned `scopeId`, publication revision, target revision, and resolved expiry when applicable. Retry the same draft ID on an uncertain publish result. If the target revision advanced, reread it and review a fresh diff before publishing. For teardown use the `endOverlay` draft without a SIL document.
- Verify artifact readiness, SDK health, and live capture independently. Prefer `struct observations verify` when supported. Otherwise use `struct observations status <scope-id> --revision <rev> --json` for the artifact, `struct telemetry guide observation_health_reports` for the health query, and `struct telemetry query --file <query.json> --json` for fresh capture. Filter logs or spans by Observation ID, service, and environment. For metrics, query the exact metric name and attributes. For a new or updated Observation, query the expected event, span, attributes, or metric after publication and after the target has run. To stop a noisy baseline, review and publish a `stopObservation` draft at its current revision when authorized. Check status and confirm that new output stops while the function still runs.

## Review observability health

1. Use the configured workspace, scope, environment, and cadence. Verify the identity. Check telemetry freshness, unresolved and recurring monitor firings, and Observation health. Group repetitions by monitor and environment, compare with the previous review, and identify gaps.
2. Send findings, time ranges, and supporting records to the configured destination. Propose tuning or cleanup where the evidence supports it. Use the alert or merged-PR workflow for authorized follow-through.
