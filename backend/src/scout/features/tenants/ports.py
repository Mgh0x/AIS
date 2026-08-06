from abc import ABC, abstractmethod

from scout.features.tenants.domain import Tenant


class TenantRepository(ABC):
    @abstractmethod
    async def get_by_id(self, tenant_id: str) -> Tenant | None: ...

    @abstractmethod
    async def get_by_slug(self, slug: str) -> Tenant | None: ...

    @abstractmethod
    async def list(self, limit: int, offset: int) -> list[Tenant]: ...

    @abstractmethod
    async def count(self) -> int: ...

    @abstractmethod
    async def save(self, tenant: Tenant) -> Tenant: ...

    @abstractmethod
    async def is_member(self, user_id: str, tenant_id: str) -> bool: ...
