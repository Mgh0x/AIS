import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from scout.common.db import Base, ProvenanceMixin, TimestampMixin
from scout.features.tenants.domain import Tenant, TenantStatus
from scout.features.tenants.ports import TenantRepository


class TenantORM(TimestampMixin, Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TenantStatus.ACTIVE.value
    )


class TenantMembershipORM(TimestampMixin, ProvenanceMixin, Base):
    """Bind an authenticated user to an active tenant boundary."""

    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "tenant_id", name="uq_tenant_membership"),
        Index("ix_tenant_membership_tenant_user", "tenant_id", "user_id"),
        CheckConstraint(
            "role_name IN ('scout', 'analyst', 'lead', 'admin', 'platform_admin')",
            name="ck_tenant_memberships_role_name",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    role_name: Mapped[str] = mapped_column(String(32), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


def from_row(row: TenantORM) -> Tenant:
    return Tenant(
        id=row.id,
        slug=row.slug,
        name=row.name,
        status=TenantStatus(row.status),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_row(tenant: Tenant, row: TenantORM | None = None) -> TenantORM:
    row = row or TenantORM(id=tenant.id)
    row.slug = tenant.slug
    row.name = tenant.name
    row.status = tenant.status.value
    return row


class SqlAlchemyTenantRepository(TenantRepository):
    """Async tenant repository bound to one request-scoped ``AsyncSession``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, tenant_id: str) -> Tenant | None:
        row = await self._session.get(TenantORM, tenant_id)
        return from_row(row) if row else None

    async def get_by_slug(self, slug: str) -> Tenant | None:
        row = await self._session.scalar(select(TenantORM).where(TenantORM.slug == slug))
        return from_row(row) if row else None

    async def list(self, limit: int, offset: int) -> list[Tenant]:
        rows = await self._session.scalars(
            select(TenantORM).order_by(TenantORM.created_at).limit(limit).offset(offset)
        )
        return [from_row(row) for row in rows]

    async def count(self) -> int:
        return int(await self._session.scalar(select(func.count()).select_from(TenantORM)) or 0)

    async def save(self, tenant: Tenant) -> Tenant:
        row = await self._session.get(TenantORM, tenant.id)
        row = to_row(tenant, row)
        self._session.add(row)
        return from_row(to_row(tenant, row))

    async def is_member(self, user_id: str, tenant_id: str) -> bool:
        try:
            user_uuid = uuid.UUID(user_id)
        except ValueError:
            return False
        stmt = select(TenantMembershipORM.id).where(
            TenantMembershipORM.user_id == user_uuid,
            TenantMembershipORM.tenant_id == tenant_id,
            TenantMembershipORM.active.is_(True),
        )
        return await self._session.scalar(stmt) is not None
