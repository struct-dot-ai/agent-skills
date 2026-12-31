# Struct Observations Reference

Reference for `struct-debug`. Load when choosing a signal, authoring SIL, or running the draft/preview/publish/verify/teardown lifecycle.

## Choose a signal

- Confirm the service runs an Observation-capable Struct SDK, polls the right `service:environment` scope, and can bind the target. Plain OTLP exporters cannot run Observations.
- **Targets:** Python uses a dotted `module` and `symbol` (function or class method). Node.js needs a guarded function in a transformed module using package + file path and lexical symbol (for example `@acme/shop/src/cart.ts` and `Cart.prototype.submit`). Check promise semantics before treating a return value as resolved.
- **Captures:** Inspect named arguments, a normal return's `result`, or escaping exception fields at `unwind` (prefer exception class over message). Only Python supports locals and selected source-verified interior points. Use bounded paths to scalars; exclude secrets, payloads, and PII. No arbitrary expressions or method calls.
- **Signal types:**
  - Individual failures -> conditional **event** (log).
  - Rates or distributions -> **counter** or **histogram** with a unit and bounded labels (never use request IDs as metric labels). Signed deltas -> **up_down_counter**; current value -> **gauge**.
  - Elapsed time and trace context -> **span** pairing entry with return and unwind (at most one span-creating Observation per function; use a span update to enrich an existing span).
- Read [SIL examples](https://docs.struct.ai/observability/observations/sil-reference.md) and [runtime requirements](https://docs.struct.ai/observability/observations/overview.md) before authoring complex rules.

### When direct capture is insufficient

1. **Check nearby boundaries:** For a Node local, read the same value at a helper argument or return. If a Python wrapper (like `functools.lru_cache` or `psycopg2.connect`) reports `incompatible` or `unsupported_capability`, observe the application caller instead.
2. **Aggregations:** SIL holds no cross-call state. Emit atomic facts or metrics and aggregate in a query or monitor.
3. **Trace causality:** Capture an existing safe branch or attempt key at both boundaries on events/spans (never as metric labels). A shared trace ID or overlapping timestamps alone cannot prove a causal edge; report ambiguity when concurrent calls are interchangeable.
4. **Minimal code fallback:** Only add explicit code instrumentation when direct capture cannot meet an exact parent-span or output contract, then verify on a fresh request.

## Publish and verify lifecycle

**Pre-deploy:** You can save a draft or (with publish authority) publish a baseline ahead of rollout. A missing target reports `target_pending` or `incompatible` on old revisions and emits nothing there; preserve the previous version as fallback during rolling deploys where supported. Defer metric monitors until samples exist and absence alerts until a full window elapses.

- **SDK compatibility:** Check the deployed SDK supports the target and reads configuration for the exact service and environment. Older Python SDKs (such as `0.5.25`) treat signed `pk-` keys as ingest-only — upgrade the SDK rather than broadening key grants. For Node spans and temporary overlays, check [Node span parenting](https://docs.struct.ai/observability/instrumentation/typescript#node-observation-span-parenting) and [temporary Node Observations](https://docs.struct.ai/observability/instrumentation/typescript#temporary-node-observations).
- **Minimal SIL example** (Python failure event; run `struct observations guide` when available):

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

1. **Validate:** `struct observations validate --file obs.sil.json --json` (or `validate_observations`).
2. **Draft and diff:** Build a draft with `serviceName`, `environment`, `target`, `expectedTargetRevision` (`0` for new scopes/overlays; otherwise current revision from `observations_status` / `struct observations scopes`), and `operations` (`{"kind":"addObservation","observationId":"<sil-id>"}`). Use `{"kind":"baseline"}` for permanent coverage, or `{"kind":"overlay","id":"<triage-id>"}` with `"completion":{"expiresAfterSeconds":900}` for temporary capture (give each overlay its own ID). Save with `struct observations draft --file draft.json --document obs.sil.json --json` and review all pages of `struct observations diff <draft-id> --json`. Stop here for draft-only requests.
3. **Optional volume preview:** Skip for routine low-volume work. Preview when requested or on potentially hot paths (requires write access; sends counts only, no captured values): `struct observations preview <draft-id> --for 5m --json`, then check `struct observations preview-status <preview-id> --json` after the first 60-second collection. Inspect rates per output and per process, installation failures, and whether counts are final. Treat matches as an upper bound; missing data, installation failures, or incomplete collection cannot establish zero traffic or justify publication. Narrow noisy rules in a new draft, and stop early with `preview-stop` or confirm expiry. Preview leaves the draft unpublished.
4. **Publish:** `struct observations publish <draft-id> --json` (retry the same draft ID on uncertain network results; if target revision moved, reread and re-diff). Record `scopeId`, publication revision, target revision, and expiry.
5. **Verify independently:** Prefer `struct observations verify <scope-id> --since 15m --json` (or `verify_observations`). Otherwise check artifact readiness (`observations_status`), SDK health (`condition_guide` with `observation_health_reports`), and fresh capture via `query_telemetry` filtered by Observation ID, service, and environment after the target runs.
6. **Teardown:** End an overlay by publishing an overlay draft with its latest revision and `[{"kind":"endOverlay"}]` (no SIL document). Stop a noisy baseline with `[{"kind":"stopObservation","observationId":"<id>"}]`. Confirm status and verify output from new invocations stops after SDK refresh while the function still runs. Already-admitted Node overlay pairs may finish before their original deadline.
