"""Async tenant repository against a real PostgreSQL (integration).

Skipped unless SC_TEST_DATABASE_URL is set (dedicated test database, per the
`integration` marker contract in pyproject.toml). The test creates the schema,
round-trips through the async session machinery (ADR-012), and cleans up
after itself.
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text

from conftest import reset_schema
from scout.common.config import Settings
from scout.features.tenants.domain import Tenant, TenantStatus
from scout.features.tenants.infrastructure import SqlAlchemyTenantRepository
from scout.infrastructure.db.session import SessionFactory

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]


@pytest.fixture
async def factory() -> SessionFactory:
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await reset_schema(session)
    yield sf
    await sf.dispose()


async def _cleanup(sf: SessionFactory, ids: list[str]) -> None:
    async with sf.session() as session:
        if ids:
            await session.execute(text("DELETE FROM tenants WHERE id = ANY(:ids)"), {"ids": ids})
        await session.commit()


async def test_tenant_repository_roundtrip(factory: SessionFactory) -> None:
    created: list[str] = []
    try:
        async with factory.session() as session:
            repo = SqlAlchemyTenantRepository(session)
            tenant = await repo.save(Tenant.create("acme-unified", "Acme FC"))
            created.append(tenant.id)
            assert tenant.status is TenantStatus.ACTIVE
            await session.commit()

        async with factory.session() as session:
            repo = SqlAlchemyTenantRepository(session)
            fetched = await repo.get_by_id(tenant.id)
            assert fetched is not None and fetched.slug == "acme-unified"
            by_slug = await repo.get_by_slug("acme-unified")
            assert by_slug is not None and by_slug.id == tenant.id
            assert await repo.count() == 1
            listed = await repo.list(limit=10, offset=0)
            assert [t.id for t in listed] == [tenant.id]
            await repo.save(tenant.suspend())
            await session.commit()

        async with factory.session() as session:
            repo = SqlAlchemyTenantRepository(session)
            assert (await repo.get_by_id(tenant.id)).status is TenantStatus.SUSPENDED
    finally:
        await _cleanup(factory, created)


async def test_tenant_slug_unique_at_db_level(factory: SessionFactory) -> None:
    import sqlalchemy.exc

    created: list[str] = []
    try:
        async with factory.session() as session:
            repo = SqlAlchemyTenantRepository(session)
            first = await repo.save(Tenant.create("unique-slug", "First"))
            created.append(first.id)
            await session.commit()
        async with factory.session() as session:
            repo = SqlAlchemyTenantRepository(session)
            await repo.save(Tenant.create("unique-slug", "Second"))
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                await session.commit()
    finally:
        await _cleanup(factory, created)
