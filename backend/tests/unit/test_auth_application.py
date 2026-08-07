"""Authentication use-case (FAZ 013) with a stub repo + hasher."""

from __future__ import annotations

from datetime import datetime

import pytest

pytest.importorskip("argon2")

from scout.common.config import Settings
from scout.common.errors import ForbiddenError, UnauthorizedError
from scout.features.auth.application import AuthService
from scout.features.auth.domain import User
from scout.features.auth.password import PasswordHasherProtocol
from scout.features.auth.ports import UserRepository
from scout.features.auth.tokens import TokenService


class StubUserRepository(UserRepository):
    def __init__(self, *users: User, roles: dict[str, list[str]] | None = None) -> None:
        self._users = {u.email: u for u in users}
        self._roles = roles or {}
        self.sessions: set[tuple[str, str]] = set()

    async def get_by_email(self, email: str) -> User | None:
        return self._users.get(email)

    async def get_by_id(self, user_id: str) -> User | None:
        return next((user for user in self._users.values() if user.id == user_id), None)

    async def roles_for(self, user_id: str) -> list[str]:
        return list(self._roles.get(user_id, []))

    async def create_session(self, user_id: str, jti: str, expires_at: datetime) -> None:
        self.sessions.add((user_id, jti))

    async def is_session_active(self, user_id: str, jti: str) -> bool:
        return (user_id, jti) in self.sessions

    async def revoke_session(self, user_id: str, jti: str) -> None:
        self.sessions.discard((user_id, jti))


class StubHasher(PasswordHasherProtocol):
    def __init__(self, expected: str) -> None:
        self._expected = expected

    def hash(self, password: str) -> str:
        return self._expected

    def verify(self, password: str, encoded_hash: str) -> bool:
        return encoded_hash == self._expected and password == "correct-password"


@pytest.fixture
def active_user() -> User:
    return User(
        id="user-1",
        email="analyst@scout.local",
        display_name="Analyst",
        active=True,
        password_hash="stored-hash",
    )


@pytest.fixture
def service(active_user: User) -> AuthService:
    repo = StubUserRepository(
        active_user,
        User(
            id="user-2",
            email="inactive@scout.local",
            display_name="Inactive",
            active=False,
            password_hash="stored-hash",
        ),
        roles={"user-1": ["analyst"], "user-2": []},
    )
    return AuthService(
        users=repo,
        hasher=StubHasher("stored-hash"),
        tokens=TokenService(Settings(_env_file=None)),
    )


async def test_authenticate_success(service: AuthService) -> None:
    result = await service.authenticate(" ANALYST@SCOUT.LOCAL ", "correct-password")
    assert result.user.id == "user-1"
    assert result.roles == ["analyst"]
    assert result.access_token
    assert result.expires_in == 3600


async def test_wrong_password_unauthorized(service: AuthService) -> None:
    with pytest.raises(UnauthorizedError) as exc:
        await service.authenticate("analyst@scout.local", "wrong-password")
    assert "Incorrect email or password" in str(exc.value.detail)


async def test_unknown_email_same_error_as_wrong_password(service: AuthService) -> None:
    with pytest.raises(UnauthorizedError) as unknown:
        await service.authenticate("nobody@scout.local", "correct-password")
    with pytest.raises(UnauthorizedError) as wrong:
        await service.authenticate("analyst@scout.local", "wrong-password")
    assert unknown.value.detail == wrong.value.detail


async def test_inactive_account_forbidden(service: AuthService) -> None:
    with pytest.raises(ForbiddenError):
        await service.authenticate("inactive@scout.local", "correct-password")


async def test_authenticated_token_roundtrips(service: AuthService) -> None:
    result = await service.authenticate("analyst@scout.local", "correct-password")
    claims = TokenService(Settings(_env_file=None)).verify(result.access_token)
    assert claims.subject == "user-1"
    assert claims.roles == ["analyst"]
