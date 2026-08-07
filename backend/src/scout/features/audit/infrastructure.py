"""Audit persistence (FAZ 015) — ORM + append-only repository.

``AuditEventORM`` lives inside the feature (constitution R1, TenantORM/UserORM
pattern); the single Base/metadata from ADR-012 stays intact. The repository
lays down the per-tenant hash chain on insert (``prev_hash`` = previous event's
``event_hash``) and never exposes update/delete.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import ForeignKey, Index, String, Uuid, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from scout.common.db import Base, TimestampMixin
from scout.features.audit.domain import (
    AuditEvent,
    AuditPage,
    compute_event_hash,
)
from scout.features.audit.ports import AuditRepository
from scout.shared import AuditEventId, TenantId


class AuditEventORM(TimestampMixin, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_entity", "entity_type", "entity_id"),
        {"comment": "append-only (WORM): UPDATE/DELETE/TRUNCATE blocked"},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    before: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    after: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class SQLAlchemyAuditRepository(AuditRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def record(self, event: AuditEvent) -> AuditEvent:
        # The chain's ordering guarantee is a strictly increasing per-tenant
        # created_at (single-writer). Without it, two events sharing a
        # timestamp make insertion order ambiguous and the chain undecidable.
        await self._s.execute(
            select(func.pg_advisory_xact_lock(func.hashtext(str(event.tenant_id.value))))
        )
        if event.created_at is None:
            event.created_at = datetime.now(UTC)
        latest = await self._max_created_at(event.tenant_id)
        if latest is not None and event.created_at <= latest:
            event.created_at = latest + timedelta(microseconds=1)
        prev = await self._last_hash(event.tenant_id)
        event_hash = compute_event_hash(
            tenant_id=event.tenant_id,
            actor=event.actor,
            action=event.action,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            before=event.before,
            after=event.after,
            created_at=event.created_at,
            prev_hash=prev,
        )
        event.prev_hash = prev
        event.event_hash = event_hash
        row = AuditEventORM(
            id=event.id.value,
            tenant_id=str(event.tenant_id.value),
            actor=event.actor,
            action=event.action,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            before=event.before,
            after=event.after,
            prev_hash=event.prev_hash,
            event_hash=event.event_hash,
            created_at=event.created_at,
        )
        self._s.add(row)
        await self._s.flush()
        return event

    async def list(
        self,
        *,
        tenant_id: TenantId,
        action: str | None = None,
        entity_type: str | None = None,
        actor: str | None = None,
        limit: int,
        offset: int,
    ) -> AuditPage:
        stmt = select(AuditEventORM).where(AuditEventORM.tenant_id == str(tenant_id.value))
        if action is not None:
            stmt = stmt.where(AuditEventORM.action == action)
        if entity_type is not None:
            stmt = stmt.where(AuditEventORM.entity_type == entity_type)
        if actor is not None:
            stmt = stmt.where(AuditEventORM.actor == actor)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self._s.scalar(count_stmt)) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(AuditEventORM.created_at.desc(), AuditEventORM.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return AuditPage(
            items=[_to_event(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    async def _last_hash(self, tenant_id: TenantId) -> str | None:
        row = (
            await self._s.scalars(
                select(AuditEventORM.event_hash)
                .where(AuditEventORM.tenant_id == str(tenant_id.value))
                .order_by(AuditEventORM.created_at.desc())
                .limit(1)
            )
        ).first()
        return str(row) if row is not None else None

    async def _max_created_at(self, tenant_id: TenantId) -> datetime | None:
        # Annotated rather than bare, so the Any that `scalar()` returns is
        # narrowed here instead of leaking out through the return type.
        value: datetime | None = await self._s.scalar(
            select(func.max(AuditEventORM.created_at)).where(
                AuditEventORM.tenant_id == str(tenant_id.value)
            )
        )
        return value


def _to_event(row: AuditEventORM) -> AuditEvent:
    return AuditEvent(
        id=AuditEventId(row.id),
        tenant_id=TenantId(row.tenant_id),
        actor=row.actor,
        action=row.action,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        before=row.before,
        after=row.after,
        prev_hash=row.prev_hash,
        event_hash=row.event_hash,
        created_at=row.created_at,
    )
