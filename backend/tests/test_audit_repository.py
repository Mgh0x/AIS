"""Audit persistence (FAZ 015) — append-only chain over real PostgreSQL.

REQ-SEC-002 proof: events persist, are tenant-isolated, and form a SHA-256
chain whose breakage ``verify_chain`` detects after a tamper. Runs only when
SC_TEST_DATABASE_URL is set (integration marker).
"""

from __future__ import annotations

import os
import uuid

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from conftest import reset_schema
from scout.common.config import Settings
from scout.features.audit.domain import AuditEvent, verify_chain
from scout.features.audit.infrastructure import SQLAlchemyAuditRepository
from scout.features.tenants.infrastructure import TenantORM
from scout.infrastructure.db.session import SessionFactory
from scout.shared import AuditEventId, TenantId

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")
# Simulating a privileged tamper (disabling the WORM trigger) needs the
# owning role: the app role deliberately cannot do this (FAZ 020, RISK-018).
# Falls back to SC_TEST_DATABASE_URL when the split isn't in use.
_OWNER_DB_URL = os.environ.get("SC_MIGRATION_DATABASE_URL") or _TEST_DB_URL

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]

_TENANT_A = uuid.UUID("aaaaaaa1-1111-4111-8111-111111111111")
_TENANT_B = uuid.UUID("aaaaaaa2-2222-4222-8222-222222222222")


def _event(tenant: str, actor: str, idx: int) -> AuditEvent:
    return AuditEvent(
        id=AuditEventId(),
        tenant_id=TenantId(tenant),
        actor=actor,
        action="decision.created",
        entity_type="decision",
        entity_id=uuid.uuid4(),
        after={"idx": idx},
    )


@pytest.fixture
async def factory() -> SessionFactory:
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await reset_schema(session)
    yield sf
    await sf.dispose()


async def _seed_tenants(session: AsyncSession) -> None:
    session.add_all(
        [
            TenantORM(id=str(_TENANT_A), slug="tenant-a", name="Tenant A", status="active"),
            TenantORM(id=str(_TENANT_B), slug="tenant-b", name="Tenant B", status="active"),
        ]
    )
    await session.flush()


async def _record(repo: SQLAlchemyAuditRepository, tenant: str, actor: str, idx: int) -> AuditEvent:
    event = _event(tenant, actor, idx)
    await repo.record(event)
    return event


async def test_chain_and_tenant_isolation(factory: SessionFactory) -> None:
    async with factory.session() as session:
        await _seed_tenants(session)
        repo = SQLAlchemyAuditRepository(session)
        ev1 = await _record(repo, str(_TENANT_A), "analyst-1", 1)
        ev3 = await _record(repo, str(_TENANT_A), "lead-1", 3)
        ev2 = await _record(repo, str(_TENANT_A), "analyst-1", 2)
        await _record(repo, str(_TENANT_B), "analyst-9", 9)
        await session.commit()

        # chain linkage is laid at insert: each event links to the previous one
        assert ev1.prev_hash is None
        assert ev1.event_hash is not None
        assert ev3.prev_hash == ev1.event_hash
        assert ev2.prev_hash == ev3.event_hash

        page_a = await repo.list(tenant_id=TenantId(str(_TENANT_A)), limit=10, offset=0)
        assert page_a.total == 3
        assert verify_chain(page_a.items) is True

        # newest first
        assert page_a.items[0].id == ev2.id
        assert page_a.items[0].action == "decision.created"

        page_b = await repo.list(tenant_id=TenantId(str(_TENANT_B)), limit=10, offset=0)
        assert page_b.total == 1
        assert verify_chain(page_b.items) is True

        page = await repo.list(
            tenant_id=TenantId(str(_TENANT_A)), actor="analyst-1", limit=10, offset=0
        )
        assert page.total == 2


async def test_tamper_detected_by_verify_chain(factory: SessionFactory) -> None:
    async with factory.session() as session:
        await _seed_tenants(session)
        repo = SQLAlchemyAuditRepository(session)
        await _record(repo, str(_TENANT_A), "analyst-1", 1)
        await _record(repo, str(_TENANT_A), "lead-1", 2)
        await _record(repo, str(_TENANT_A), "analyst-1", 3)
        await session.commit()

        # tamper with the middle event's reported change detail, bypassing the
        # API entirely — using a genuinely separate owner-role connection, the
        # same way a real privileged DBA/attacker would, not the app's own
        # (deliberately unprivileged) session (FAZ 020, RISK-018).
        rows = (
            await session.scalars(
                text("SELECT id FROM audit_events WHERE tenant_id = :t ORDER BY created_at, id"),
                {"t": str(_TENANT_A)},
            )
        ).all()
        middle_id = rows[1]
        owner_conn = await asyncpg.connect(
            (_OWNER_DB_URL or "").replace("postgresql+asyncpg://", "postgresql://")
        )
        try:
            await owner_conn.execute("ALTER TABLE audit_events DISABLE TRIGGER USER")
            await owner_conn.execute(
                "UPDATE audit_events SET after = jsonb_build_object('idx', 999) WHERE id = $1",
                middle_id,
            )
            await owner_conn.execute("ALTER TABLE audit_events ENABLE TRIGGER USER")
        finally:
            await owner_conn.close()

        page = await repo.list(tenant_id=TenantId(str(_TENANT_A)), limit=10, offset=0)
        assert page.total == 3
        assert verify_chain(page.items) is False


async def test_append_only_surface(factory: SessionFactory) -> None:
    async with factory.session() as session:
        repo = SQLAlchemyAuditRepository(session)
        for method in ("update", "delete", "upsert"):
            assert not hasattr(repo, method), f"{method} must not exist on the audit repository"
