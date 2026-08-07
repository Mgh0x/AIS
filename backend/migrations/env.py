"""Alembic migration environment — the single async persistence stack (ADR-012).

The connectable is an async SQLAlchemy engine (asyncpg). Alembic itself runs
synchronously; the async DBAPI is bridged through ``run_sync`` (R2026-014).

The database URL is never hardcoded: it comes from the one Settings contract
(FAZ 009) so migrations always follow the same config as the application.
``target_metadata`` is the single ``Base.metadata`` registry — every ORM module
must be imported here so autogenerate sees all tables (one metadata = exactly
what Alembic needs, per ADR-012's FAZ 016 clause).
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# SIDE-EFFECT IMPORTS — do not remove, and do not "clean up" as unused.
# Importing each module registers its ORM tables on the shared Base.metadata
# that `target_metadata` points at below. Drop one and autogenerate silently
# stops seeing those tables, which surfaces as a bogus "drop table" revision
# rather than as an error. `alembic check` in CI is the backstop.
# (scout.common.db supplies Base + the shared mixins.)
import scout.common.db
import scout.features.audit.infrastructure
import scout.features.auth.infrastructure
import scout.features.tenants.infrastructure
import scout.infrastructure.db.models  # noqa: F401
from scout.common.config import get_settings
from scout.common.db import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Single source of truth for the target URL (FAZ 09) — overrides alembic.ini.
# Migrations always run as the owning role (FAZ 020, RISK-018): SC_MIGRATION_
# DATABASE_URL when set, else SC_DATABASE_URL (pre-split / bootstrap).
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.resolved_migration_database_url())

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Render SQL without a DB connection (`alembic upgrade head --sql`)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
