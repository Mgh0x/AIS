"""JWT access-token issuance and verification (FAZ 013).

Single-service trust boundary: the same API signs and verifies, so HS256 with
a rotated, non-default secret (>=32 bytes, enforced by Settings) is the
documented 2026-acceptable choice; the algorithm list is **pinned** on verify
(never read from the header — blocks alg-confusion). Every token carries
`sub`, `roles`, `iat`, `exp`, `nbf`, `jti`, `iss`, `aud` and the `kid` header
for future rotation; verification requires and validates them all. Asymmetric
signing + JWKS is the documented FAZ 097 upgrade path, not a FAZ 013 need.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

import jwt
from jwt.types import Options

from scout.common.config import Settings
from scout.common.errors import UnauthorizedError

_ALGORITHM = "HS256"
_CLOCK_SKEW_SECONDS = 10
_REQUIRED_CLAIMS = ("exp", "iat", "nbf", "sub", "jti", "iss", "aud")


@dataclass(frozen=True, slots=True)
class TokenClaims:
    subject: str
    roles: list[str]
    jti: str
    issued_at: datetime
    expires_at: datetime


class TokenService:
    def __init__(self, settings: Settings) -> None:
        self._secret = settings.jwt_secret.get_secret_value()
        self._issuer = settings.jwt_issuer
        self._audience = settings.jwt_audience
        self._key_id = settings.jwt_key_id
        self._ttl = timedelta(minutes=settings.jwt_ttl_minutes)

    @property
    def ttl_seconds(self) -> int:
        return int(self._ttl.total_seconds())

    def issue(self, subject: str, roles: list[str], *, now: datetime | None = None) -> str:
        issued_at = now or datetime.now(UTC)
        payload = {
            "sub": subject,
            "roles": roles,
            "iat": issued_at,
            "exp": issued_at + self._ttl,
            "nbf": issued_at,
            "jti": uuid.uuid4().hex,
            "iss": self._issuer,
            "aud": self._audience,
        }
        return jwt.encode(
            payload,
            self._secret,
            algorithm=_ALGORITHM,
            headers={"kid": self._key_id},
        )

    def verify(self, token: str) -> TokenClaims:
        options: Options = cast(Options, {"require": list(_REQUIRED_CLAIMS)})
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[_ALGORITHM],
                issuer=self._issuer,
                audience=self._audience,
                options=options,
                leeway=_CLOCK_SKEW_SECONDS,
            )
        except jwt.PyJWTError:
            raise UnauthorizedError("Invalid or expired token.") from None
        return TokenClaims(
            subject=str(payload["sub"]),
            roles=list(payload.get("roles", [])),
            jti=str(payload["jti"]),
            issued_at=datetime.fromtimestamp(payload["iat"], tz=UTC),
            expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
        )
