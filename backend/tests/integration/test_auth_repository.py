"""Async user repository against a real PostgreSQL (integration).

Same contract as test_tenants_repository.py: skipped unless
SC_TEST_DATABASE_URL is set; creates schema, round-trips, cleans up.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text

from conftest import reset_schema
from scout.common.config import Settings
from scout.features.auth.domain import User
from scout.features.auth.infrastructure import SqlAlchemyUserRepository, UserORM, UserRoleORM
from scout.infrastructure.db.session import SessionFactory

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]

_USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


@pytest.fixture
async def factory() -> SessionFactory:
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await reset_schema(session)
    yield sf
    await sf.dispose()


async def test_user_repository_roundtrip(factory: SessionFactory) -> None:
    created_ids: list[str] = []
    try:
        async with factory.session() as session:
            session.add(
                UserORM(
                    id=_USER_ID,
                    email="integration@scout.local",
                    password_hash="$argon2id$integration-hash",
                    display_name="Integration",
                    active=True,
                )
            )
            await session.flush()
            session.add(
                UserRoleORM(
                    id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
                    user_id=_USER_ID,
                    role_name="scout",
                )
            )
            session.add(
                UserRoleORM(
                    id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
                    user_id=_USER_ID,
                    role_name="admin",
                )
            )
            created_ids.append("11111111-1111-1111-1111-111111111111")
            await session.commit()

        async with factory.session() as session:
            repo = SqlAlchemyUserRepository(session)
            user = await repo.get_by_email("integration@scout.local")
            assert isinstance(user, User)
            assert user.id == "11111111-1111-1111-1111-111111111111"
            assert user.password_hash == "$argon2id$integration-hash"
            assert user.active is True
            roles = await repo.roles_for(user.id)
            assert roles == ["admin", "scout"]

        async with factory.session() as session:
            repo = SqlAlchemyUserRepository(session)
            assert await repo.get_by_email("missing@scout.local") is None
            assert await repo.roles_for("99999999-9999-9999-9999-999999999999") == []
    finally:
        async with factory.session() as session:
            if created_ids:
                await session.execute(
                    text("DELETE FROM user_roles WHERE user_id = ANY(:ids)"),
                    {"ids": created_ids},
                )
                await session.execute(
                    text("DELETE FROM users WHERE id = ANY(:ids)"),
                    {"ids": created_ids},
                )
            await session.commit()
