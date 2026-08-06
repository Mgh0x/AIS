"""OpenTelemetry setup for the scout-api service (FAZ 010 foundation).

Pattern (research R2026-007): the app exports OTLP (HTTP) to the local OTel
collector; the collector fans out to its debug exporter and to Prometheus
(:8889) for scraping. No vendor coupling in app code.

Idempotent by design: callers may invoke setup from tests or reloads; a second
call with the same providers is a no-op. Shutdown flushes pending spans/metrics
via the providers (each provider owns and shuts down its processors/readers).

Note (R2026-008, SDK 1.44): the global `set_tracer_provider`/`set_meter_provider`
API is one-shot per process — attempts to rebind after shutdown only log a
warning and are ignored. We therefore never reset the globals on shutdown, and
`instrument_app` is always given our providers explicitly so the app's spans and
metrics flow to them regardless of global binding state.
"""

from __future__ import annotations

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio

from scout.common.config import Settings

_tracer_provider: TracerProvider | None = None
_meter_provider: MeterProvider | None = None


def _resource(settings: Settings) -> Resource:
    return Resource.create({"service.name": settings.otel_service_name})


def setup_telemetry(app: FastAPI, settings: Settings) -> bool:
    """Initialize providers and instrument the app.

    Returns True when telemetry was initialized, False when it was already
    active or disabled by settings.
    """
    global _tracer_provider, _meter_provider
    if not settings.otel_enabled:
        return False
    if _tracer_provider is not None or _meter_provider is not None:
        return False
    _tracer_provider = TracerProvider(
        resource=_resource(settings),
        sampler=ParentBasedTraceIdRatio(settings.otel_sample_ratio),
    )
    _tracer_provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/traces")
        )
    )
    trace.set_tracer_provider(_tracer_provider)
    _meter_provider = MeterProvider(
        resource=_resource(settings),
        metric_readers=[
            PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/metrics"),
                export_interval_millis=30_000,
            )
        ],
    )
    metrics.set_meter_provider(_meter_provider)
    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=_tracer_provider,
        meter_provider=_meter_provider,
    )
    return True


def get_meter() -> metrics.Meter:
    return metrics.get_meter("scout", version="0.1.0")


def shutdown_telemetry() -> None:
    """Flush and tear down providers (called on app shutdown).

    Globals are not reset: the set_*_provider API is one-shot per process
    (SDK 1.44+), so rebinding attempts would only warn. instrument_app holds
    explicit references, so a fresh setup binds a fresh app to fresh providers.
    """
    global _tracer_provider, _meter_provider
    if _tracer_provider is not None:
        _tracer_provider.shutdown()
        _tracer_provider = None
    if _meter_provider is not None:
        _meter_provider.shutdown()
        _meter_provider = None
