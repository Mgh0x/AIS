"""Shared pytest fixtures.

Domain tests here need no database; the `metric_factory` fixture builds valid
ContextualMetric instances so tests stay readable. Integration-tagged tests
(pytest marker `integration`) skip when `SC_TEST_DATABASE_URL` is unset, and
reset the ``public`` schema through ``reset_schema`` so they are independent
of run order and of the migration chain's audit WORM triggers.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from scout.domain.metrics.envelope import (
    ContextualMetric,
    DataQualityGrade,
    GameState,
)
from scout.shared import SourceVersion

_MIGRATION_READY = False
_RESET_TABLES = (
    "auth_sessions",
    "user_roles",
    "users",
    "tenant_memberships",
    "audit_events",
    "decisions",
    "decision_evidence",
    "ingestion_runs",
    "dataset_capabilities",
    "raw_manifests",
    "provenance_history",
    "lineage_links",
    "datasets",
    "providers",
    "licenses",
    "identity_resolutions",
    "player_aliases",
    "provider_player_mappings",
    "player_field_confidences",
    "player_memberships",
    "player_season_metrics",
    "model_registry",
    "metric_definitions",
    "role_requirements",
    "roles",
    "clubs",
    "venues",
    "stages",
    "seasons",
    "provider_ids",
    "positions",
    "countries",
    "federations",
    "competitions",
    "players",
    "league_strengths",
    "tenants",
)


def _migration_dsn() -> str:
    """Owner-role connection string for schema DDL, independent of the app role.

    Prefers SC_MIGRATION_DATABASE_URL so DB-gated tests can point
    SC_TEST_DATABASE_URL at the least-privilege ``scout_app`` role (FAZ 020,
    RISK-018) while schema setup/teardown still runs as the owner — the same
    split ``migrations/env.py`` and the app's own config use.
    """
    url = os.environ.get("SC_MIGRATION_DATABASE_URL") or os.environ["SC_TEST_DATABASE_URL"]
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def reset_schema(session: AsyncSession) -> None:
    """Drop and rebuild the schema through the deployed migration chain.

    Gives each DB-gated fixture an identical, empty slate regardless of what
    earlier tests left behind, while ensuring repository tests exercise the
    same triggers and constraints as production. ``session`` is accepted for
    call-site compatibility (most fixtures build it right before this call
    and keep using it afterward) but is not used for the privileged
    operations below — those always run through the owner role so this
    works whether the caller's own session is the owner or ``scout_app``.
    """
    global _MIGRATION_READY
    dsn = _migration_dsn()

    if not _MIGRATION_READY:
        owner_conn = await asyncpg.connect(dsn)
        try:
            await owner_conn.execute("DROP SCHEMA public CASCADE")
            await owner_conn.execute("CREATE SCHEMA public")
        finally:
            await owner_conn.close()
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["SC_DATABASE_URL"] = (
            os.environ.get("SC_MIGRATION_DATABASE_URL") or os.environ["SC_TEST_DATABASE_URL"]
        )
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stdout + result.stderr)
        _MIGRATION_READY = True
        return

    table_names = ", ".join(f'public."{name}"' for name in _RESET_TABLES)
    owner_conn = await asyncpg.connect(dsn)
    try:
        await owner_conn.execute("ALTER TABLE public.audit_events DISABLE TRIGGER USER")
        await owner_conn.execute("ALTER TABLE public.raw_manifests DISABLE TRIGGER USER")
        await owner_conn.execute("ALTER TABLE public.provenance_history DISABLE TRIGGER USER")
        await owner_conn.execute(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE")
        await owner_conn.execute("ALTER TABLE public.provenance_history ENABLE TRIGGER USER")
        await owner_conn.execute("ALTER TABLE public.raw_manifests ENABLE TRIGGER USER")
        await owner_conn.execute("ALTER TABLE public.audit_events ENABLE TRIGGER USER")
    finally:
        await owner_conn.close()


@pytest.fixture
def metric_factory():
    def build(**overrides) -> ContextualMetric:
        base: dict = {
            "metric_key": "progressive_carries",
            "value": 120.0,
            "per90": 8.0,
            "minutes": 1800,
            "samples": 20,
            "game_state": GameState.OPEN_DRAW,
            "opponent_quality_index": 0.5,
            "league_strength_index": 0.6,
            "reliability": 0.8,
            "confidence": 0.7,
            "data_quality": DataQualityGrade.B,
            "source": SourceVersion(source="provider-a", version="v1"),
        }
        base.update(overrides)
        if "ci_low" not in overrides and "ci_high" not in overrides:
            base["ci_low"] = base["per90"] - 1.0
            base["ci_high"] = base["per90"] + 1.0
        return ContextualMetric(**base)

    return build
