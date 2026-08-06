"""Audit event endpoints (FAZ 015).

`GET /v1/audit/events` is the auditor's read surface: admin-only
(`require_any_role(ROLE_ADMIN)`), tenant-scoped through the BC-1 boundary like
every data route, paged, newest first. The write side is attached to mutation
routes (decision.create), never exposed here — the trail is append-only.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from scout.api.deps import (
    CurrentUser,
    RootDep,
    SessionDep,
    TenantContextDep,
    require_any_role,
)
from scout.api.schemas import AuditEventResponse, PageResponse
from scout.features.audit.domain import AuditEvent, AuditPage
from scout.features.auth.roles import ROLE_ADMIN
from scout.shared import TenantId

router = APIRouter(prefix="/audit", tags=["audit"])


def _to_response(event: AuditEvent) -> AuditEventResponse:
    return AuditEventResponse(
        id=event.id.value,
        actor=event.actor,
        action=event.action,
        entity_type=event.entity_type,
        entity_id=event.entity_id,
        before=event.before,
        after=event.after,
        prev_hash=event.prev_hash,
        event_hash=event.event_hash or "",
        created_at=event.created_at,
    )


@router.get("/events", response_model=PageResponse[AuditEventResponse])
async def list_audit_events(
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_ADMIN))],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
    action: str | None = Query(default=None, max_length=32),
    entity_type: str | None = Query(default=None, max_length=32),
    actor: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PageResponse[AuditEventResponse]:
    page: AuditPage = await root.audit(session).list(
        tenant_id=TenantId(tenant.tenant_id),
        action=action,
        entity_type=entity_type,
        actor=actor,
        limit=limit,
        offset=offset,
    )
    return PageResponse[AuditEventResponse](
        total=page.total,
        page=page.page,
        page_size=page.page_size,
        items=[_to_response(e) for e in page.items],
    )
