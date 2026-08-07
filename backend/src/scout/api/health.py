"""Readiness probing for /health/ready (deepened at FAZ 010).

Each dependency is probed independently and reported; the app never crashes
when a dependency is down — it reports "degraded" so orchestrators can act.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import text

from scout.common.config import Settings
from scout.infrastructure.db.session import SessionFactory

Probe = Callable[[], Awaitable[dict[str, Any]]]


async def _probe_db(session_factory: SessionFactory) -> dict[str, Any]:
    try:
        async with asyncio.timeout(2.0):
            async with session_factory.session() as session:
                await session.execute(text("SELECT 1"))
        return {"status": "ok"}
    # Broad on purpose: a readiness probe reports any failure as degraded and
    # must never itself raise.
    except Exception as exc:
        return {"status": "error", "detail": type(exc).__name__}


async def _probe_redis(settings: Settings) -> dict[str, Any]:
    import redis.asyncio as aioredis

    client = aioredis.from_url(settings.redis_url, socket_timeout=2.0)
    try:
        async with asyncio.timeout(2.0):
            await client.ping()
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": type(exc).__name__}
    finally:
        await client.aclose()


async def _probe_model(settings: Settings, root: Any) -> dict[str, Any]:
    try:
        async with asyncio.timeout(2.0):
            await root.model()
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": type(exc).__name__}


async def check_readiness(
    settings: Settings,
    session_factory: SessionFactory,
    root: Any,
) -> dict[str, Any]:
    """Probe db/redis/model and return the readiness report."""
    names = ("db", "redis", "model")
    probes = (
        _probe_db(session_factory),
        _probe_redis(settings),
        _probe_model(settings, root),
    )
    values = await asyncio.gather(*probes)
    results = dict(zip(names, values, strict=True))
    all_ok = all(part.get("status") == "ok" for part in results.values())
    return {
        "status": "ready" if all_ok else "degraded",
        "components": results,
    }
