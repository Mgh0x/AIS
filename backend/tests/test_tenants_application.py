"""Tenant use-cases against an in-memory async repository (BC-1 application)."""

from __future__ import annotations

import pytest

from scout.common.errors import ConflictError, NotFoundError
from scout.features.tenants.application import TenantUseCases
from scout.features.tenants.domain import Tenant, TenantStatus
from scout.features.tenants.ports import TenantRepository


class InMemoryTenantRepository(TenantRepository):
    def __init__(self) -> None:
        self._rows: dict[str, Tenant] = {}

    async def get_by_id(self, tenant_id: str) -> Tenant | None:
        return self._rows.get(tenant_id)

    async def get_by_slug(self, slug: str) -> Tenant | None:
        return next((t for t in self._rows.values() if t.slug == slug), None)

    async def list(self, limit: int, offset: int) -> list[Tenant]:
        ordered = sorted(self._rows.values(), key=lambda t: t.created_at)
        return ordered[offset : offset + limit]

    async def count(self) -> int:
        return len(self._rows)

    async def save(self, tenant: Tenant) -> Tenant:
        self._rows[tenant.id] = tenant
        return tenant

    async def is_member(self, user_id: str, tenant_id: str) -> bool:
        return user_id == "user-1" and tenant_id in self._rows


@pytest.fixture
def use_cases() -> TenantUseCases:
    return TenantUseCases(InMemoryTenantRepository())


async def test_create_roundtrip(use_cases: TenantUseCases) -> None:
    tenant = await use_cases.create("acme", "Acme FC")
    fetched = await use_cases.get(tenant.id)
    assert fetched.slug == "acme"
    assert fetched.name == "Acme FC"


async def test_create_duplicate_slug_conflict(use_cases: TenantUseCases) -> None:
    await use_cases.create("acme", "Acme FC")
    with pytest.raises(ConflictError):
        await use_cases.create("acme", "Other")


async def test_get_unknown_tenant_not_found(use_cases: TenantUseCases) -> None:
    with pytest.raises(NotFoundError):
        await use_cases.get("missing-id")


async def test_suspend_and_resume_through_use_cases(use_cases: TenantUseCases) -> None:
    tenant = await use_cases.create("acme", "Acme FC")
    suspended = await use_cases.suspend(tenant.id)
    assert suspended.status is TenantStatus.SUSPENDED
    assert (await use_cases.get(tenant.id)).status is TenantStatus.SUSPENDED
    resumed = await use_cases.resume(tenant.id)
    assert resumed.status is TenantStatus.ACTIVE


async def test_list_pagination(use_cases: TenantUseCases) -> None:
    for slug in ("alpha", "beta", "gamma"):
        await use_cases.create(slug, slug.title())
    tenants, total = await use_cases.list(limit=2, offset=1)
    assert total == 3
    assert [t.slug for t in tenants] == ["beta", "gamma"]
