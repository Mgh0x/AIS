"""Audit repository port (FAZ 015).

Write-once surface by design: only ``record`` and ``list`` exist. There is no
update, delete, or upsert — an audit trail that can be mutated is not a trail
(R2026-013). Immutability at the application surface is complemented by the
hash chain the repository lays down at insert, and by DB-level controls that
arrive with Alembic (FAZ 016).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from scout.features.audit.domain import AuditEvent, AuditPage
from scout.shared import TenantId


class AuditRepository(ABC):
    @abstractmethod
    async def record(self, event: AuditEvent) -> AuditEvent: ...

    @abstractmethod
    async def list(
        self,
        *,
        tenant_id: TenantId,
        action: str | None = None,
        entity_type: str | None = None,
        actor: str | None = None,
        limit: int,
        offset: int,
    ) -> AuditPage: ...
