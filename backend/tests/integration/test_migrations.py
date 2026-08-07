"""Alembic migration layer (FAZ 016) — DB-gated integration proof.

Builds the schema purely from the migration chain (0001 initial schema +
0002 audit WORM) on the integration DB, then asserts:

- all application tables plus ``alembic_version`` exist,
- the three WORM triggers on ``audit_events`` exist and UPDATE/DELETE/TRUNCATE
  are rejected at the store (SQLSTATE 55000),
- ``alembic check`` reports **zero drift** between the migration chain and the
  ORM metadata (models are exactly what the migrations produce).

Runs only when SC_TEST_DATABASE_URL is set (integration marker). Destructive
by design: it DROPs and recreates ``public`` before running the chain; every
other DB-gated test re-provisions its own schema via ``create_all`` so the
order does not matter.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")
# DROP SCHEMA / CREATE TABLE requires the owning role (FAZ 020, RISK-018):
# scout_app deliberately cannot do this. Falls back to SC_TEST_DATABASE_URL
# so this test is unaffected when the split isn't in use.
_MIGRATION_DB_URL = os.environ.get("SC_MIGRATION_DATABASE_URL") or _TEST_DB_URL

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]
    _SYNC_URL = ""
else:
    _SYNC_URL = (_MIGRATION_DB_URL or _TEST_DB_URL).replace(
        "postgresql+asyncpg://", "postgresql://"
    )

_ROOT = Path(__file__).resolve().parents[2]

_APP_TABLES = {
    "audit_events",
    "auth_sessions",
    "clubs",
    "competitions",
    "countries",
    "datasets",
    "decision_evidence",
    "decisions",
    "federations",
    "identity_resolutions",
    "ingestion_runs",
    "dataset_capabilities",
    "league_strengths",
    "licenses",
    "lineage_links",
    "metric_definitions",
    "model_registry",
    "player_aliases",
    "player_field_confidences",
    "player_memberships",
    "player_season_metrics",
    "players",
    "positions",
    "provenance_history",
    "provider_ids",
    "provider_player_mappings",
    "providers",
    "raw_manifests",
    "role_requirements",
    "roles",
    "seasons",
    "stages",
    "tenants",
    "tenant_memberships",
    "user_roles",
    "users",
    "venues",
}


def _run_alembic(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["SC_DATABASE_URL"] = _MIGRATION_DB_URL or _TEST_DB_URL
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=str(_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_migration_chain_is_consistent_and_audit_is_worm() -> None:
    with psycopg.connect(_SYNC_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")

        # -- the migration chain builds the whole schema ---------------------
        up = _run_alembic(["upgrade", "head"])
        assert up.returncode == 0, up.stderr
        assert "0001" in (up.stdout + up.stderr)
        assert "0002" in (up.stdout + up.stderr)

        rows = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
        tables = {r[0] for r in rows}
        assert tables == _APP_TABLES | {"alembic_version"}
        assert len(tables) == 38
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]

        check_names = {
            row[0]
            for row in conn.execute(
                "SELECT conname FROM pg_constraint "
                "WHERE contype = 'c' AND conrelid::regclass::text NOT LIKE 'pg_%'"
            ).fetchall()
        }
        assert {
            "ck_players_ck_players_duplicate_of_not_self",
            "ck_player_memberships_ck_player_membership_dates",
            "ck_player_field_confidences_ck_field_confidence_range",
            "ck_identity_resolutions_ck_identity_resolution_distinct_players",
            "ck_player_season_metrics_ck_psm_counts",
            "ck_decisions_ck_decision_context_nonnegative",
            "ck_raw_manifests_ck_raw_manifest_byte_size",
            "ck_tenant_memberships_ck_tenant_memberships_role_name",
        } <= check_names

        # -- audit_events is WORM at the store --------------------------------
        trigger_rows = conn.execute(
            "SELECT tgname FROM pg_trigger "
            "WHERE tgrelid = 'audit_events'::regclass AND NOT tgisinternal"
        ).fetchall()
        triggers = {r[0] for r in trigger_rows}
        assert triggers == {
            "trg_audit_events_block_update",
            "trg_audit_events_block_delete",
            "trg_audit_events_block_truncate",
        }

        tenant_id = "ffffffff-1111-4111-8111-111111111111"
        conn.execute(
            "INSERT INTO tenants (id, slug, name, status) VALUES (%s, 'worm', 'Worm', 'active')",
            (tenant_id,),
        )
        conn.execute(
            "INSERT INTO audit_events (id, tenant_id, actor, action, entity_type, event_hash) "
            "VALUES (gen_random_uuid(), %s, 'admin', 'decision.created', 'decision', 'abc')",
            (tenant_id,),
        )
        for stmt in (
            "UPDATE audit_events SET actor = 'x'",
            "DELETE FROM audit_events",
            "TRUNCATE audit_events",
        ):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
                conn.execute(stmt)

    # -- models and migrations are in lockstep ---------------------------------
    check = _run_alembic(["check"])
    assert check.returncode == 0, check.stdout + check.stderr
    assert "No new upgrade operations detected" in (check.stdout + check.stderr)
