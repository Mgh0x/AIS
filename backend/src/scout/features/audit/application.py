"""Audit use-cases (FAZ 015).

``AuditService`` is the single entry point for recording and reading audit
events. Recording is deliberately small — one call with the full fact
(actor/action/target/tenant/change) — so every mutation site can audit
without ceremony; reading is tenant-scoped and admins-only at the route layer.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from scout.features.audit.domain import AuditEvent, AuditPage
from scout.features.audit.ports import AuditRepository
from scout.shared import AuditEventId, TenantId


class AuditService:
    def __init__(self, repo: AuditRepository) -> None:
        self._repo = repo

    async def record(
        self,
        *,
        actor: str,
        action: str,
        entity_type: str,
        tenant_id: TenantId,
        entity_id: uuid.UUID | None = None,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            id=AuditEventId(),
            tenant_id=tenant_id,
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
            created_at=datetime.now(UTC),
        )
        await self._repo.record(event)
        return event

    async def list(
        self,
        *,
        tenant_id: TenantId,
        action: str | None = None,
        entity_type: str | None = None,
        actor: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> AuditPage:
        return await self._repo.list(
            tenant_id=tenant_id,
            action=action,
            entity_type=entity_type,
            actor=actor,
            limit=limit,
            offset=offset,
        )
