"""Async SQLAlchemy engine + session factory (the single session machinery).

ADR-012: the async stack is canonical. The ORM ``Base`` is the shared-kernel
one from ``scout.common.db`` (single metadata registry with naming
convention); ``SessionFactory`` provides request-scoped ``AsyncSession``
instances bound to one startup-created engine.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from scout.common.config import Settings
from scout.common.db import Base

__all__ = ["Base", "SessionFactory"]


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class SessionFactory:
    def __init__(self, settings: Settings) -> None:
        self._context: dict[str, Any] = {}
        self._engine = create_engine(settings)
        self._maker = create_session_factory(self._engine)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._maker() as session:
            yield session

    async def dispose(self) -> None:
        await self._engine.dispose()
