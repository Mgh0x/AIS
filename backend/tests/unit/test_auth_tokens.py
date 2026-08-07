"""JWT access-token issuance/verification (FAZ 013)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from scout.common.config import Settings
from scout.common.errors import UnauthorizedError
from scout.features.auth.tokens import TokenService


@pytest.fixture
def service() -> TokenService:
    settings = Settings(_env_file=None)
    return TokenService(settings)


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def test_issue_verify_roundtrip(service: TokenService, now: datetime) -> None:
    token = service.issue("user-1", ["analyst"], now=now)
    claims = service.verify(token)
    assert claims.subject == "user-1"
    assert claims.roles == ["analyst"]
    assert claims.jti
    assert claims.issued_at == now
    assert claims.expires_at == now + timedelta(minutes=60)


def test_expiration_enforced(service: TokenService, now: datetime) -> None:
    token = service.issue("user-1", [], now=now)
    payload = jwt.decode(
        token,
        Settings(_env_file=None).jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        audience="scout-api",
        options={"verify_exp": False},
    )
    payload["exp"] = int((now - timedelta(minutes=1)).timestamp())
    expired = jwt.encode(
        payload,
        Settings(_env_file=None).jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    with pytest.raises(UnauthorizedError):
        service.verify(expired)


def test_tampered_token_rejected(service: TokenService) -> None:
    token = service.issue("user-1", [])
    tampered = token[:-6] + ("ABCDEF" if token.endswith(("012345", "abcdef")) else "xYZ123")
    with pytest.raises(UnauthorizedError):
        service.verify(tampered)


def test_wrong_issuer_rejected(service: TokenService, now: datetime) -> None:
    secret = Settings(_env_file=None).jwt_secret.get_secret_value()
    forged = jwt.encode(
        {
            "sub": "user-1",
            "roles": ["admin"],
            "iat": now,
            "exp": now + timedelta(minutes=60),
            "nbf": now,
            "jti": "x",
            "iss": "evil-issuer",
            "aud": "scout-api",
        },
        secret,
        algorithm="HS256",
    )
    with pytest.raises(UnauthorizedError):
        service.verify(forged)


def test_wrong_audience_rejected(service: TokenService, now: datetime) -> None:
    secret = Settings(_env_file=None).jwt_secret.get_secret_value()
    forged = jwt.encode(
        {
            "sub": "user-1",
            "roles": [],
            "iat": now,
            "exp": now + timedelta(minutes=60),
            "nbf": now,
            "jti": "x",
            "iss": "scout-api",
            "aud": "other-api",
        },
        secret,
        algorithm="HS256",
    )
    with pytest.raises(UnauthorizedError):
        service.verify(forged)


def test_alg_none_rejected(service: TokenService, now: datetime) -> None:
    forged = jwt.encode(
        {
            "sub": "user-1",
            "roles": ["admin"],
            "iat": now,
            "exp": now + timedelta(hours=24),
            "nbf": now,
            "jti": "x",
            "iss": "scout-api",
            "aud": "scout-api",
        },
        None,
        algorithm="none",
    )
    with pytest.raises(UnauthorizedError):
        service.verify(forged)


def test_missing_claims_rejected(service: TokenService, now: datetime) -> None:
    secret = Settings(_env_file=None).jwt_secret.get_secret_value()
    partial = jwt.encode({"sub": "user-1"}, secret, algorithm="HS256")
    with pytest.raises(UnauthorizedError):
        service.verify(partial)


def test_kid_header_present(service: TokenService, now: datetime) -> None:
    token = service.issue("user-1", [])
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "HS256"
    assert header["kid"] == "scout-1"


def test_ttl_seconds(service: TokenService) -> None:
    assert service.ttl_seconds == 3600
