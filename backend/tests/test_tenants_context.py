"""Tenant context resolution — the BC-1 boundary contract (SC_TENANT_HEADER)."""

from __future__ import annotations

import pytest

from scout.common.errors import ForbiddenError, NotFoundError, TenantRequiredError
from scout.features.tenants.application import resolve_tenant_context
from scout.features.tenants.domain import Tenant
from scout.features.tenants.ports import TenantRepository


class StubTenantRepository(TenantRepository):
    def __init__(self, *tenants: Tenant) -> None:
        self._rows = {t.id: t for t in tenants}

    async def get_by_id(self, tenant_id: str) -> Tenant | None:
        return self._rows.get(tenant_id)

    async def is_member(self, user_id: str, tenant_id: str) -> bool:
        return user_id == "user-1" and tenant_id in self._rows

    async def get_by_slug(self, slug: str) -> Tenant | None:  # pragma: no cover
        raise NotImplementedError

    async def list(self, limit: int, offset: int) -> list[Tenant]:  # pragma: no cover
        raise NotImplementedError

    async def count(self) -> int:  # pragma: no cover
        raise NotImplementedError

    async def save(self, tenant: Tenant) -> Tenant:  # pragma: no cover
        raise NotImplementedError


@pytest.fixture
def repo() -> StubTenantRepository:
    return StubTenantRepository(Tenant(id="acme", slug="acme", name="Acme FC"))


async def test_missing_header_raises_tenant_required(repo: StubTenantRepository) -> None:
    with pytest.raises(TenantRequiredError):
        await resolve_tenant_context(repo, None, "user-1")


async def test_blank_header_raises_tenant_required(repo: StubTenantRepository) -> None:
    with pytest.raises(TenantRequiredError):
        await resolve_tenant_context(repo, "   ", "user-1")


async def test_unknown_tenant_raises_not_found(repo: StubTenantRepository) -> None:
    with pytest.raises(NotFoundError):
        await resolve_tenant_context(repo, "no-such-tenant", "user-1")


async def test_valid_header_yields_tenant_context(repo: StubTenantRepository) -> None:
    ctx = await resolve_tenant_context(repo, "acme", "user-1")
    assert ctx.tenant_id == "acme"
    assert ctx.tenant_slug == "acme"


async def test_unbound_user_is_forbidden(repo: StubTenantRepository) -> None:
    with pytest.raises(ForbiddenError):
        await resolve_tenant_context(repo, "acme", "user-2")


async def test_header_is_stripped(repo: StubTenantRepository) -> None:
    ctx = await resolve_tenant_context(repo, " acme ", "user-1")
    assert ctx.tenant_id == "acme"
