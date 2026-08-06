"""SCOUT API entrypoint.

Configures runtime (session factory + composition root + telemetry) at
startup and exposes health endpoints. Readiness probes db/redis/model
(deepened at FAZ 010); route wiring lands at the API milestones.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.responses import Response

from scout.api.audit import router as audit_router
from scout.api.auth import router as auth_router
from scout.api.decisions import router as decisions_router
from scout.api.deps import configure_runtime, get_root, get_session_factory
from scout.api.health import check_readiness
from scout.api.metrics import RequestMetricsMiddleware
from scout.api.provenance import router as provenance_router
from scout.common.config import get_settings
from scout.common.errors import ScoutError
from scout.common.logging import configure_logging
from scout.infrastructure.observability.telemetry import (
    setup_telemetry,
    shutdown_telemetry,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    configure_runtime(settings)
    try:
        yield
    finally:
        shutdown_telemetry()
        await get_session_factory().dispose()


app = FastAPI(
    title="SCOUT — Football Recruitment Intelligence",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
    redoc_url=None,
)

apps_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=apps_settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", apps_settings.tenant_header],
)


@app.middleware("http")
async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    incoming = request.headers.get("X-Request-ID")
    try:
        request_id = str(uuid.UUID(incoming)) if incoming else str(uuid.uuid4())
    except ValueError:
        request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Observability wiring happens at module level, in the order required by the
# OTel Python FastAPI instrumentation (see research R2026-007):
#   1. metrics middleware first (module level — Starlette forbids add_middleware
#      once the app has started),
#   2. instrument_app right after app creation (its documented usage; calling it
#      from lifespan silently produced no spans during VALIDATE).
# setup_telemetry returns without side effects when SC_OTEL_ENABLED=false
# (tests/dev default), and is idempotent across imports.
app.add_middleware(RequestMetricsMiddleware)
setup_telemetry(app, apps_settings)

app.include_router(auth_router, prefix=apps_settings.api_prefix)
app.include_router(decisions_router, prefix=apps_settings.api_prefix)
app.include_router(audit_router, prefix=apps_settings.api_prefix)
app.include_router(provenance_router, prefix=apps_settings.api_prefix)


@app.exception_handler(ScoutError)
async def scout_error_handler(request: Request, exc: ScoutError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "detail": exc.detail, "request_id": request.state.request_id},
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Keep dependency and handler failures on one documented envelope."""
    if isinstance(exc.detail, dict) and "code" in exc.detail and "detail" in exc.detail:
        content = exc.detail
    else:
        code_by_status = {
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            409: "conflict",
            422: "validation_error",
            429: "rate_limited",
        }
        content = {
            "code": code_by_status.get(exc.status_code, "unknown"),
            "detail": str(exc.detail),
        }
    content["request_id"] = request.state.request_id
    return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)


@app.get("/health/live")
async def health_live() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready")
async def health_ready() -> JSONResponse:
    settings = get_settings()
    report = await check_readiness(settings, get_session_factory(), get_root())
    code = (
        status.HTTP_200_OK if report["status"] == "ready" else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=code, content=report)
