"""Observability foundation tests (FAZ 010).

Covers: readiness probe aggregation (ready vs degraded — never crashes), the
real db probe error path, structlog↔OTel trace correlation, telemetry setup
idempotency and disabled behavior, and new config defaults/validation.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI

pytest.importorskip("opentelemetry")

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from pydantic import ValidationError

import scout.api.health as health
from scout.api.health import check_readiness
from scout.common.config import Settings
from scout.common.logging import otel_span_context
from scout.infrastructure.observability import telemetry
from scout.infrastructure.observability.telemetry import setup_telemetry


def _settings() -> Settings:
    return Settings(_env_file=None, otel_enabled=False)


class _BrokenSessionFactory:
    class _Ctx:
        async def __aenter__(self) -> Any:
            raise ConnectionRefusedError("no db")

        async def __aexit__(self, _e: Any, _v: Any, _t: Any) -> None:
            return None

    def session(self) -> Any:
        return self._Ctx()


async def test_ready_when_all_probes_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _ok(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"status": "ok"}

    monkeypatch.setattr(health, "_probe_db", _ok)
    monkeypatch.setattr(health, "_probe_redis", _ok)
    monkeypatch.setattr(health, "_probe_model", _ok)
    report = await check_readiness(_settings(), object(), object())  # type: ignore[arg-type]
    assert report["status"] == "ready"
    assert all(p == {"status": "ok"} for p in report["components"].values())


async def test_ready_reports_degraded_and_component_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fail(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"status": "error", "detail": "boom"}

    monkeypatch.setattr(health, "_probe_redis", _fail)
    monkeypatch.setattr(health, "_probe_model", _fail)
    report = await check_readiness(
        _settings(),
        _BrokenSessionFactory(),  # real _probe_db → ConnectionRefusedError
        object(),
    )
    assert report["status"] == "degraded"
    assert report["components"]["db"] == {"status": "error", "detail": "ConnectionRefusedError"}
    assert report["components"]["redis"] == {"status": "error", "detail": "boom"}
    assert report["components"]["model"] == {"status": "error", "detail": "boom"}


def test_span_context_processor_injects_trace_ids() -> None:
    provider = TracerProvider()
    trace.set_tracer_provider(provider)
    try:
        tracer = trace.get_tracer("test")
        with tracer.start_as_current_span("s") as span:
            event = otel_span_context(None, "info", {})  # type: ignore[arg-type]
            ctx = span.get_span_context()
            assert event["trace_id"] == format(ctx.trace_id, "032x")
            assert event["span_id"] == format(ctx.span_id, "016x")
    finally:
        provider.shutdown()


def test_span_context_processor_noop_without_span() -> None:
    trace.set_tracer_provider(TracerProvider())
    event = otel_span_context(None, "info", {"k": "v"})  # type: ignore[arg-type]
    assert event == {"k": "v"}


def test_setup_telemetry_disabled_is_noop() -> None:
    app = FastAPI()
    assert setup_telemetry(app, _settings()) is False


def test_setup_telemetry_idempotent_and_shutdownable() -> None:
    settings = Settings(_env_file=None, otel_enabled=True)
    first = setup_telemetry(FastAPI(), settings)
    second = setup_telemetry(FastAPI(), settings)
    assert first is True
    assert second is False
    telemetry.shutdown_telemetry()
    assert setup_telemetry(FastAPI(), settings) is True
    telemetry.shutdown_telemetry()


def test_otel_config_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.otel_service_name == "scout-api"
    assert settings.otel_sample_ratio == 1.0


def test_instrument_module_level_with_metrics_middleware_produces_spans() -> None:
    """Regression: instrumentation must be applied at module level, not inside
    lifespan — the module-level ordering (metrics middleware then instrument_app,
    as in scout.api.main) is the pattern that actually emits FastAPI spans."""
    from fastapi.testclient import TestClient
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from scout.api.metrics import RequestMetricsMiddleware

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    app = FastAPI()
    app.add_middleware(RequestMetricsMiddleware)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)

    @app.get("/z")
    async def z() -> dict[str, str]:
        return {"ok": "true"}

    try:
        with TestClient(app) as client:
            assert client.get("/z").status_code == 200
        spans = exporter.get_finished_spans()
        assert any(s.name == "GET /z" for s in spans), f"no server span, got: {names(spans)}"
    finally:
        provider.shutdown()
        exporter.clear()


def names(spans: list[Any]) -> list[str]:
    from opentelemetry.sdk.trace import ReadableSpan

    return [s.name for s in spans if isinstance(s, ReadableSpan)]


@pytest.mark.parametrize("bad", ["0", "1.5", "-0.1"])
def test_otel_sample_ratio_out_of_range_rejected(bad: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, otel_sample_ratio=bad)  # type: ignore[arg-type]
