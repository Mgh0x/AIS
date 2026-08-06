"""Tenant-scoped decision persistence — data-layer isolation proof (FAZ 014).

REQ-SEC-001 cross-tenant proof: a decision saved under tenant A is invisible
to every repository call scoped to tenant B (get -> None, list -> empty),
while tenant A sees it. Runs only when SC_TEST_DATABASE_URL is set.
"""

from __future__ import annotations

import os
import uuid

import pytest

from conftest import reset_schema
from scout.common.config import Settings
from scout.domain.decisions.entities import Decision, DecisionScoreResult, Verdict
from scout.features.tenants.infrastructure import TenantORM
from scout.infrastructure.db.repositories import SQLDecisionRepository
from scout.infrastructure.db.seed import CLUB_ACADEMY, PLAYER_A, ROLE_WINGER, seed
from scout.infrastructure.db.session import SessionFactory
from scout.shared import ClubId, DecisionId, PlayerId, RoleId, TenantId

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]

_TENANT_A = uuid.UUID("aaaaaaa1-1111-4111-8111-111111111111")
_TENANT_B = uuid.UUID("aaaaaaa2-2222-4222-8222-222222222222")


def _decision(tenant: str, created_by: str = "system") -> Decision:
    return Decision(
        id=DecisionId(),
        club_id=ClubId(CLUB_ACADEMY),
        player_id=PlayerId(PLAYER_A),
        role_id=RoleId(ROLE_WINGER),
        tenant_id=TenantId(tenant),
        created_by=created_by,
        result=DecisionScoreResult(
            verdict=Verdict.RECOMMENDED,
            score=0.72,
            probability=0.71,
            confidence=0.8,
            ci_low=0.62,
            ci_high=0.8,
            rules_component=0.9,
            model_component=0.5,
            model_version="m1",
            training_version="t1",
            data_quality="B",
        ),
    )


@pytest.fixture
async def factory() -> SessionFactory:
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await reset_schema(session)
    yield sf
    await sf.dispose()
    await sf.dispose()


async def test_decision_tenant_isolation(factory: SessionFactory) -> None:
    async with factory.session() as session:
        session.add_all(
            [
                TenantORM(id=str(_TENANT_A), slug="tenant-a", name="Tenant A", status="active"),
                TenantORM(id=str(_TENANT_B), slug="tenant-b", name="Tenant B", status="active"),
            ]
        )
        await session.flush()

        # seed provides the decision-pipeline references (club/player/role/metrics)
        await seed(session)
        repo = SQLDecisionRepository(session)

        decision_a = _decision(str(_TENANT_A), created_by="analyst-1")
        await repo.save(decision_a)
        await session.commit()

        # same-tenant visibility
        found = await repo.get(decision_a.id, tenant_id=TenantId(str(_TENANT_A)))
        assert found is not None
        assert found.id == decision_a.id
        assert found.tenant_id == decision_a.tenant_id
        assert found.created_by == "analyst-1"

        # cross-tenant reads are invisible at the data layer
        cross = await repo.get(decision_a.id, tenant_id=TenantId(str(_TENANT_B)))
        assert cross is None

        listed_b = await repo.list(tenant_id=TenantId(str(_TENANT_B)), limit=10, offset=0)
        assert listed_b.total == 0
        assert listed_b.items == []

        listed_a = await repo.list(tenant_id=TenantId(str(_TENANT_A)), limit=10, offset=0)
        assert listed_a.total == 1
        assert listed_a.items[0].id == decision_a.id


async def test_save_rejects_missing_tenant(factory: SessionFactory) -> None:
    async with factory.session() as session:
        session.add(TenantORM(id=str(_TENANT_A), slug="tenant-a", name="Tenant A", status="active"))
        await session.flush()
        repo = SQLDecisionRepository(session)
        orphan = _decision(str(_TENANT_A))
        orphan.tenant_id = None
        with pytest.raises(ValueError):
            await repo.save(orphan)
