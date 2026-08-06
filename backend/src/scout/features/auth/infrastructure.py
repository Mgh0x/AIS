import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from scout.common.db import Base, ProvenanceMixin, TimestampMixin
from scout.features.auth.domain import User
from scout.features.auth.ports import UserRepository


class UserORM(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(server_default="true", nullable=False)


class UserRoleORM(TimestampMixin, Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_name", name="uq_user_role"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role_name: Mapped[str] = mapped_column(String(32), nullable=False)


class AuthSessionORM(TimestampMixin, ProvenanceMixin, Base):
    """Server-side session record used for revocation and status changes."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("jti", name="uq_auth_session_jti"),
        Index("ix_auth_session_user_jti", "user_id", "jti"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    jti: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def from_row(row: UserORM) -> User:
    return User(
        id=str(row.id),
        email=row.email,
        display_name=row.display_name,
        active=row.active,
        password_hash=row.password_hash,
    )


class SqlAlchemyUserRepository(UserRepository):
    """Async user repository over the shared ``AsyncSession`` (ADR-012)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: str) -> User | None:
        try:
            row = await self._session.get(UserORM, uuid.UUID(user_id))
        except ValueError:
            return None
        return from_row(row) if row else None

    async def get_by_email(self, email: str) -> User | None:
        row = await self._session.scalar(select(UserORM).where(UserORM.email == email))
        return from_row(row) if row else None

    async def roles_for(self, user_id: str) -> list[str]:
        rows = await self._session.scalars(
            select(UserRoleORM.role_name).where(UserRoleORM.user_id == user_id)
        )
        return sorted(rows.all())

    async def create_session(self, user_id: str, jti: str, expires_at: datetime) -> None:
        self._session.add(
            AuthSessionORM(
                user_id=uuid.UUID(user_id),
                jti=jti,
                expires_at=expires_at,
                source="auth",
                version="1",
            )
        )
        await self._session.flush()

    async def is_session_active(self, user_id: str, jti: str) -> bool:
        try:
            user_uuid = uuid.UUID(user_id)
        except ValueError:
            return False
        row = await self._session.scalar(
            select(AuthSessionORM).where(
                AuthSessionORM.user_id == user_uuid,
                AuthSessionORM.jti == jti,
                AuthSessionORM.revoked_at.is_(None),
            )
        )
        return row is not None

    async def revoke_session(self, user_id: str, jti: str) -> None:
        try:
            user_uuid = uuid.UUID(user_id)
        except ValueError:
            return
        row = await self._session.scalar(
            select(AuthSessionORM).where(
                AuthSessionORM.user_id == user_uuid,
                AuthSessionORM.jti == jti,
                AuthSessionORM.revoked_at.is_(None),
            )
        )
        if row is not None:
            from datetime import UTC

            row.revoked_at = datetime.now(UTC)
