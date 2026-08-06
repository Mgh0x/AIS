# FAZ 010 — Observability Foundation

**Status:** COMPLETE · **Date:** 2026-08-05
**Scope (ROADMAP):** observability wiring end-to-end: structured logs correlated
with traces, readiness probing, app metrics + spans via OTLP to the collector →
Prometheus/Grafana, all configurable and machine-gated.
**Prereqs:** FAZ 008 (local infra up) · FAZ 009 (config) · **Next:** FAZ 011 (Domain Map & Bounded Contexts)

---

## 1. Objective

Make the service observable by default without coupling to any vendor: request
metrics with bounded (low-cardinality) attributes, FastAPI server spans, and
structlog records correlated with trace context — all exported OTLP(HTTP) to the
local collector (debug exporter + Prometheus :8889). Readiness must degrade
gracefully (never crash) when dependencies are down. Instrumentation must be
safe to run without the stack (disabled by default) and idempotent under reloads
and tests.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-010-01 | Metrics carry only low-cardinality attributes (`method`, `route` template, `status_class`) — never request/tenant ids | Each attribute combination is a time series; unbounded ids explode series and cost (research R2026-007) |
| D-010-02 | OTLP(HTTP) to the local collector; Prometheus scraping is the collector's job | No vendor coupling in app code; infra already provisions collector + prometheus (FAZ 008) |
| D-010-03 | Instrumentation applied at **module level**, in order: metrics middleware → `setup_telemetry`/`instrument_app` | OTel's documented pattern; instrumenting from lifespan produced zero spans (research R2026-008, VALIDATE issue 1) |
| D-010-04 | `instrument_app` always receives explicit `tracer_provider`/`meter_provider` | `set_*_provider` is one-shot per process (SDK 1.44) — explicit binding keeps the app's telemetry flowing regardless of global state |
| D-010-05 | Readiness = per-component probes (db/redis/model, 2s timeout each), aggregated to `ready`/`degraded`; never raises | Orchestrators need a stable liveness/readiness contract even when infra is down |
| D-010-06 | `SC_OTEL_ENABLED=false` by default; setup is a no-op when disabled and idempotent when enabled; `shutdown_telemetry` flushes and tears down providers | Dev/tests unaffected without the stack; reloads and multi-app tests stay safe |
| D-010-07 | Sampling via `ParentBasedTraceIdRatio` (`SC_OTEL_SAMPLE_RATIO`), service name via `SC_OTEL_SERVICE_NAME` | Standard trace-sampling controls; env-configurable, validated (FAZ 009 patterns) |
| D-010-08 | structlog processor `otel_span_context` attaches current trace/span ids to log records when a span is active | Log↔trace correlation without log forwarding from the app |

## 3. Implementation

- `backend/src/scout/api/health.py` — `check_readiness` + per-dependency probes
  (`_probe_db` SQL `SELECT 1`, `_probe_redis` ping, `_probe_model`) with 2s
  `asyncio.timeout` each; report `ready`/`degraded` + per-component status/detail.
- `backend/src/scout/api/metrics.py` — `RequestMetricsMiddleware`
  (BaseHTTPMiddleware): `scout.http.requests` counter + `scout.http.request.duration`
  histogram with `method`/`route`/`status_class` labels; unmatched (non-APIRoute)
  paths labeled `route="unmatched"` to keep cardinality bounded.
- `backend/src/scout/infrastructure/observability/telemetry.py` —
  `setup_telemetry(app, settings)` (disabled no-op; idempotent; OTLP HTTP
  exporters; `ParentBasedTraceIdRatio` sampler; explicit provider injection into
  `FastAPIInstrumentor.instrument_app`), `get_meter()`, `shutdown_telemetry()`
  (flush + tear down; no global resets — one-shot API per D-010-04).
- `backend/src/scout/common/logging.py` — `otel_span_context` structlog
  processor (trace_id/span_id enrichment when a span is active).
- `backend/src/scout/api/main.py` — module-level wiring: `RequestMetricsMiddleware`
  then `setup_telemetry(app, settings)` (order per D-010-03); lifespan keeps
  logging/runtime config and `shutdown_telemetry`.
- `backend/src/scout/common/config.py` — `SC_OTEL_ENABLED`, `SC_OTEL_SERVICE_NAME`,
  `SC_OTEL_SAMPLE_RATIO` (0..1 validated), `SC_OTEL_EXPORTER_OTLP_ENDPOINT`
  (documented in `docs/CONFIGURATION.md`).
- `backend/tests/test_observability.py` — 11 tests (readiness aggregation and
  failure paths, span-context processor with/without span, setup disabled
  no-op, setup idempotency + shutdownability, otel config defaults, sample
  ratio validation, module-level instrumentation regression).

## 4. Validation

- Gates: ruff clean, mypy clean (36 modules), **56 tests passed** (45 prior + 11
  observability), `constitution_check.py` → `0 fail(s), 0 warn(s)`.
- New regression test `test_instrument_module_level_with_metrics_middleware_produces_spans`
  pins the module-level pattern with an in-memory exporter; it fails when
  instrumentation is deferred to lifespan (span-less), proving the fix.
- Live E2E (real server, `SC_OTEL_ENABLED=true`, collector up):
  - Collector debug exporter received **traces** (`"resource spans": 1, spans: 20`
    for 6 requests) — previously **0** spans.
  - Prometheus :8889 exposed `scout_http_requests_total`/`scout_http_request_duration_seconds`
    (scout scope) and the instrumentation's own `http_server_duration_milliseconds`
    (fastapi scope).
- Unit-level: readiness returns `degraded` (not crash) with db connection
  refused and redis/model failures; `otel_span_context` injects trace ids only
  inside an active span.

### Issues found during VALIDATE
1. **Lifespan instrumentation emits no spans.** `instrument_app` does its
   middleware-stack surgery eagerly (wrapped `build_middleware_stack`); deferred
   to lifespan it silently produced 0 spans while metrics flowed. Fixed by
   module-level wiring (D-010-03, research R2026-008).
2. **SDK 1.44 `InMemorySpanExporter` not re-exported** from
   `opentelemetry.sdk.trace.export` — import from the `in_memory_span_exporter`
   submodule in tests.
3. **Global provider override is one-shot** ("Overriding of current TracerProvider
   is not allowed"): `shutdown_telemetry`'s `ProxyTracerProvider()` reset and any
   post-shutdown rebind are ignored. Fixed: explicit provider injection into
   `instrument_app`; resets removed (D-010-04).
4. `/docs`-style Starlette mounts are not `APIRoute`s → labeled `route="unmatched"`
   (bounded by design, matches D-010-01).

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-010-01 | Metrics middleware uses the global meter (created at stack build); in a setup→shutdown→setup test cycle it degrades to NoOp | Accepted: production binds the global meter at module-level setup before the stack is built; cycle behavior is test-only and warned |
| SR-010-02 | `otel_span_context` only covers structlog records emitted inside an active span; standalone loggers (CLI scripts) stay uncorrelated | Accepted: correlation is a server-side feature; scripts can start their own spans later |
| SR-010-03 | FastAPI instrumentation emits its own `http_server.*` metrics alongside `scout.*`; both reach Prometheus | Accepted: scout.* is the owned contract; fastapi.* adds standard semconv data at no config cost |
| SR-010-04 | No dashboards provisioned for the new metrics yet (Grafana datasource exists from FAZ 008) | Grafana provisioning when a real dashboard set is agreed (SR-008-02 carry-over) |
| SR-010-05 | Span flush depends on `BatchSpanProcessor` + app-shutdown flush | Standard OTel behavior; collector batch processor adds latency tolerance (FAZ 008 config) |
| SR-010-06 | OTLP exporter failures (collector down) are non-fatal and silently retried | Intended: observability must not break requests; alerting on exporter health is a later ops concern |

## 6. Risk Impact

- No new risks. Closes the "backend not instrumented" gap that RISK-014/015
  (ops posture) and FAZ 008 assumed would land here.
- Readiness contract (`/health/ready` never crashes) reduces the "orchestrator
  blindsided by dependency outage" class; log↔trace correlation reduces
  debugging friction (supporting REQ-OPS).

## 7. Artifacts

- `backend/src/scout/{api/health.py, api/metrics.py, infrastructure/observability/telemetry.py}`,
  `common/logging.py` processor, `common/config.py` OTEL vars, `api/main.py` wiring.
- `backend/tests/test_observability.py` (11 tests, incl. span regression).
- Research: R2026-007 (metric cardinality), R2026-008 (FastAPI instrumentation
  placement). RESEARCH_LOG encoding repaired (R2026-006 was stored with
  corrupted cp1252/UTF-8 bytes — rewritten clean).
