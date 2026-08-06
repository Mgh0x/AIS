from dataclasses import dataclass

from scout.common.errors import ConflictError, ForbiddenError, NotFoundError, TenantRequiredError
from scout.common.tenant import TenantContext
from scout.features.tenants.domain import Tenant, TenantStatus
from scout.features.tenants.ports import TenantRepository


@dataclass(slots=True)
class TenantUseCases:
    repo: TenantRepository

    async def create(self, slug: str, name: str) -> Tenant:
        if await self.repo.get_by_slug(slug) is not None:
            raise ConflictError(f"Tenant with slug '{slug}' already exists.")
        tenant = Tenant.create(slug, name)
        return await self.repo.save(tenant)

    async def get(self, tenant_id: str) -> Tenant:
        tenant = await self.repo.get_by_id(tenant_id)
        if tenant is None:
            raise NotFoundError(f"Tenant '{tenant_id}' not found.")
        return tenant

    async def suspend(self, tenant_id: str) -> Tenant:
        tenant = await self.get(tenant_id)
        return await self.repo.save(tenant.suspend())

    async def resume(self, tenant_id: str) -> Tenant:
        tenant = await self.get(tenant_id)
        return await self.repo.save(tenant.resume())

    async def list(self, limit: int = 100, offset: int = 0) -> tuple[list[Tenant], int]:
        return await self.repo.list(limit, offset), await self.repo.count()


async def resolve_tenant_context(
    repo: TenantRepository, header_value: str | None, user_id: str
) -> TenantContext:
    """Resolve the request tenant from the ``SC_TENANT_HEADER`` value.

    BC-1 boundary contract (domain-map §4): tenant context enters at the
    boundary via the header contract and nothing reaches back into BC-1's
    model. Missing header is a `TenantRequiredError` (400); an unknown id is a
    `NotFoundError` (404). A valid tenant must also be an active membership of
    the authenticated user. This function is shared by the API dependency and
    tests.
    """
    if not header_value or not header_value.strip():
        raise TenantRequiredError
    tenant = await repo.get_by_id(header_value.strip())
    if tenant is None:
        raise NotFoundError(f"Tenant '{header_value.strip()}' not found.")
    if tenant.status is not TenantStatus.ACTIVE or not await repo.is_member(user_id, tenant.id):
        raise ForbiddenError("User is not an active member of this tenant.")
    return TenantContext(tenant_id=tenant.id, tenant_slug=tenant.slug)
