"""Authentication use-case (FAZ 013).

`authenticate` is the only entry point: it validates credentials, loads roles,
and issues the access token. Error messages are deliberately identical for
"unknown email" and "wrong password" so the API never reveals which
usernames exist (account-enumeration prevention); an inactive account is a
distinct, explicit 403.
"""

from __future__ import annotations

from dataclasses import dataclass

from scout.common.errors import ForbiddenError, UnauthorizedError
from scout.features.auth.domain import User
from scout.features.auth.password import PasswordHasherProtocol
from scout.features.auth.ports import UserRepository
from scout.features.auth.tokens import TokenService

_BAD_CREDENTIALS = "Incorrect email or password."


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    user: User
    roles: list[str]
    access_token: str
    expires_in: int


class AuthService:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasherProtocol,
        tokens: TokenService,
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._tokens = tokens

    async def authenticate(self, email: str, password: str) -> AuthenticatedSession:
        user = await self._users.get_by_email(email.strip().lower())
        if user is None or not self._hasher.verify(password, user.password_hash):
            raise UnauthorizedError(_BAD_CREDENTIALS)
        if not user.active:
            raise ForbiddenError("Account is inactive.")
        roles = await self._users.roles_for(user.id)
        token = self._tokens.issue(user.id, roles)
        claims = self._tokens.verify(token)
        await self._users.create_session(user.id, claims.jti, claims.expires_at)
        return AuthenticatedSession(
            user=user,
            roles=roles,
            access_token=token,
            expires_in=self._tokens.ttl_seconds,
        )
