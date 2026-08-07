"""Proof that the app role can no longer bypass audit_events WORM (RISK-018).

Phase 020 remediation follow-up: the independent audit reproduced that the
role the application connects as could ``ALTER TABLE audit_events DISABLE
TRIGGER USER`` and tamper with the audit trail, because that role also owned
every table. Migration ``0011`` creates a non-owning ``scout_app`` role with
only the DML the app actually needs (SELECT/INSERT/UPDATE/DELETE on ordinary
tables; SELECT/INSERT only on the two WORM tables, no ownership anywhere).

This test connects directly as ``scout_app`` (not through the owner-level
fixtures every other DB-gated test uses) and proves, against the real
migrated schema:
  1. scout_app can still do the DML the app actually needs (insert an audit
     event) — the fix does not just lock everything down and break the app.
  2. scout_app cannot UPDATE audit_events at all (denied by grant, before the
     trigger is even reached).
  3. scout_app cannot disable the WORM trigger (denied by ownership check) —
     the exact command that previously succeeded as the owning role.

Uses raw asyncpg rather than the ORM/SessionFactory machinery: this is a
database-privilege boundary test, not an application-behavior test, and a
direct connection keeps it independent of any other test's schema-reset
timing.
"""

from __future__ import annotations

import os
import uuid

import asyncpg
import pytest

pytestmark = pytest.mark.integration

_OWNER_URL = os.environ.get("SC_TEST_DATABASE_URL")
_MIGRATION_URL = os.environ.get("SC_MIGRATION_DATABASE_URL", _OWNER_URL)
_APP_URL = os.environ.get(
    "SC_APP_ROLE_TEST_URL",
    "postgresql://scout_app:scout-app-dev-only@localhost:5432/scout_test",
)

if not _OWNER_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]


def _asyncpg_dsn(sqlalchemy_url: str) -> str:
    """SQLAlchemy uses postgresql+asyncpg://; asyncpg.connect wants postgresql://."""
    return sqlalchemy_url.replace("postgresql+asyncpg://", "postgresql://")


@pytest.fixture
async def seeded_tenant() -> str:
    """A real tenant row, inserted via the owning role, for audit_events' FK."""
    tenant_id = str(uuid.uuid4())
    owner_conn = await asyncpg.connect(_asyncpg_dsn(_MIGRATION_URL or _OWNER_URL))
    try:
        await owner_conn.execute(
            "INSERT INTO tenants (id, slug, name, status, created_at, updated_at) "
            "VALUES ($1, $2, $3, 'active', now(), now())",
            tenant_id,
            f"role-sep-{tenant_id[:8]}",
            "Role Separation Test Tenant",
        )
        yield tenant_id
    finally:
        # The WORM trigger blocks DELETE even for the owner; disabling it for
        # cleanup is a legitimate owner-only operation this fixture exercises
        # deliberately, distinct from the app role's inability to do the same.
        await owner_conn.execute("ALTER TABLE audit_events DISABLE TRIGGER USER")
        await owner_conn.execute("DELETE FROM audit_events WHERE tenant_id = $1", tenant_id)
        await owner_conn.execute("ALTER TABLE audit_events ENABLE TRIGGER USER")
        await owner_conn.execute("DELETE FROM tenants WHERE id = $1", tenant_id)
        await owner_conn.close()


async def test_app_role_can_still_insert_audit_events(seeded_tenant: str) -> None:
    """The fix must not break the app's actual, legitimate need to write audit rows."""
    conn = await asyncpg.connect(_asyncpg_dsn(_APP_URL))
    try:
        await conn.execute(
            "INSERT INTO audit_events "
            "(id, tenant_id, actor, action, entity_type, event_hash, created_at, updated_at) "
            "VALUES ($1, $2, 'role-sep-test', 'decision.created', 'decision', $3, now(), now())",
            str(uuid.uuid4()),
            seeded_tenant,
            "0" * 64,
        )
    finally:
        await conn.close()


async def test_app_role_cannot_update_audit_events() -> None:
    """Denied by GRANT — scout_app has SELECT/INSERT only, no UPDATE at all."""
    conn = await asyncpg.connect(_asyncpg_dsn(_APP_URL))
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("UPDATE audit_events SET actor = 'tampered' WHERE false")
    finally:
        await conn.close()


async def test_app_role_cannot_disable_worm_trigger() -> None:
    """The exact command GPT-5.6's audit reproduced succeeding as the owner role."""
    conn = await asyncpg.connect(_asyncpg_dsn(_APP_URL))
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("ALTER TABLE audit_events DISABLE TRIGGER USER")
    finally:
        await conn.close()


async def test_app_role_still_has_full_dml_on_ordinary_tables(seeded_tenant: str) -> None:
    """Least privilege must not be over-broad: normal tables keep full DML."""
    conn = await asyncpg.connect(_asyncpg_dsn(_APP_URL))
    try:
        await conn.execute(
            "UPDATE tenants SET name = 'Renamed by scout_app' WHERE id = $1", seeded_tenant
        )
        row = await conn.fetchrow("SELECT name FROM tenants WHERE id = $1", seeded_tenant)
        assert row["name"] == "Renamed by scout_app"
    finally:
        await conn.close()
