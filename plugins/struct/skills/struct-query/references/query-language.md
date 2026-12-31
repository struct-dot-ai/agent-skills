# Struct Query Language and Cloud Usage

Reference for `struct-query`. Load when writing Struct QL query documents or checking Struct Cloud telemetry usage and plans. See the full [Struct QL docs](https://docs.struct.ai/observability/query-language.md) and `struct telemetry guide`.

## Document structure

- Top-level keys: `kind` (`"query"`), `range` (`{"last": "1h"}` or ISO-8601 `{"start", "end"}`), `result` (`raw`, `scalar`, `table`, `time_series`, `distribution`, `fields`, `trace`), `queries` (array with `name`, `signal`, `filter`, `aggregation`, `groupBy`, `having`, `order`, `limit`, `select`, `metric`, `shift`, `cursor`), plus optional `formulas`, `output`, `step`, `traceId`.
- **Standard fields:**
  - `traces`: `service.name`, `span.name`, `kind` (`server`, `client`, `internal`, `producer`, `consumer`), `status` (`ok`, `error`, `unset`), `status.message`, `duration` (ms), `trace_id`, `span_id`, `parent_span_id`, `timestamp`
  - `logs`: `service.name`, `severity_text`, `severity_number` (`>= 17` is error), `body`, `trace_id`, `span_id`, `timestamp`
  - `metrics`: `service.name` and the metric's labels
  - All signals: `scope.name`, `scope.version`; prefix `attributes.<key>` for explicit attributes and `resource.<key>` for resource attributes (for example `resource.deployment.environment.name`).

## Filters and log search

- Operators: comparisons (`=`, `!=`, `>`, `>=`, `<`, `<=`), `LIKE` / `ILIKE` (`%` wildcard), `REGEXP`, `CONTAINS`, `BETWEEN`, `IN`, `EXISTS`, `has` / `hasAny`, `hasToken`, and `trace_id IN query('other')`. Precedence: `NOT` > `AND` > `OR`.
- **Fast log body search:** Prefer `hasToken(body, 'timeout')` (exact case-sensitive whole word, no spaces/punctuation) so Struct uses the word index. Bare text, `CONTAINS`, and `ILIKE` scan every log body in the range.

## Metrics and percentiles

| Metric type | `time` reducer | `space` reducer |
| --- | --- | --- |
| Gauge | `latest`, `avg`, `min`, `max`, `sum`, `count` | `sum`, `avg`, `min`, `max`, `pNN` |
| Counter | `increase`, `rate`, `latest` | `sum`, `avg`, `min`, `max`, `pNN` |
| `updown_counter` | `latest`, `avg`, `min`, `max`, `sum`, `count`, `increase`, `rate` | `sum`, `avg`, `min`, `max`, `pNN` |
| Histogram | Omit `time` | `pNN` (pooled), `avg`, `max`, `min` (delta + min/max only) |

Percentiles use `p` + number in `(0, 100)` with up to two decimals (`p50`, `p95`, `p99.9` — not `p05` or `p99.90`). On traces/logs percentiles read raw rows (up to 30 days); on histograms they interpolate within buckets.

## Worked examples

These examples aggregate across environments; the metric example also spans services. For a scoped investigation, add filters for the confirmed service and `resource.deployment.environment.name`.

Top 10 routes by 5xx count in the last hour:

```json
{
  "kind": "query",
  "range": { "last": "1h" },
  "result": "table",
  "queries": [{
    "name": "errors",
    "signal": "traces",
    "filter": "service.name = 'checkout-api' AND http.response.status_code >= 500",
    "aggregation": "count()",
    "groupBy": ["http.route"],
    "order": [{ "by": "errors", "direction": "desc" }],
    "limit": 10
  }]
}
```

Latest max queue depth metric by queue:

```json
{
  "kind": "query",
  "range": { "last": "1h" },
  "result": "table",
  "queries": [{
    "name": "backlog",
    "signal": "metrics",
    "metric": { "metric": "queue_depth", "time": "latest", "space": "max" },
    "groupBy": ["queue"]
  }]
}
```

## Struct Cloud telemetry usage and plans

Discuss plans only when relevant or if ingestion stops. Check activation, claim deadlines, permissions, and caps first (`struct telemetry usage` or MCP `get_telemetry_usage` as admin).

- **Struct Cloud telemetry:** Free includes 10 GB/month; Team includes 100 GB for $40/month, then $0.40 per started GB ([pricing](https://struct.ai/#pricing), [Struct plans](https://app.struct.ai/settings?tab=plan&change=observability)). Compact Observations typically meter fewer bytes than conventional OpenTelemetry logs/spans.
- **Struct Agent:** Optional add-on for managed investigations ([Struct Agent plans](https://app.struct.ai/settings?tab=plan&change=agent)). Telemetry upgrades leave agent credits unchanged. Never purchase or change billing through this plugin.
