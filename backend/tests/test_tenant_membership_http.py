"""Real end-to-end proof that HTTP tenant resolution enforces membership.

Phase 020 remediation follow-up: the independent audit's C-001 finding
("Tenant context is caller-controlled and not user-bound") was fixed at the
repository/domain level (``resolve_tenant_context`` now requires an active
``tenant_memberships`` row), but no persisted regression test exercised the
fix through the real ASGI request path — every existing HTTP test
(``test_authz_http.py``) overrides ``get_tenant_context`` with a fake that
only checks header presence, never touching the real membership check.

This test does NOT override ``get_tenant_context`` or ``authorize_token`` —
both run unmodified against a real PostgreSQL database, over the real HTTP
path. Only ``get_session``/``get_root`` are overridden, purely to point at
the isolated test database rather than whatever runtime another test's
``lifespan`` may have already configured process-wide.
"""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from conftest import reset_schema
from scout.common.config import Settings
from scout.features.auth.infrastructure import UserORM, UserRoleORM
from scout.features.auth.password import build_argon2_hasher
from scout.features.auth.roles import ROLE_ADMIN
from scout.features.tenants.infrastructure import TenantMembershipORM, TenantORM
from scout.infrastructure.db.session import SessionFactory
from scout.infrastructure.ml.wiring import build_root

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]

_TENANT_A = "cccccca1-1111-4111-8111-111111111111"
_TENANT_B = "cccccca2-2222-4222-8222-222222222222"
_USER_ID = uuid.UUID("ccccccc3-3333-4333-8333-333333333333")
_EMAIL = "member-a-only@example.test"
_PASSWORD = "correct horse battery staple 42"


@pytest.fixture
def client_and_session():
    """Synchronous fixture: TestClient drives the ASGI app on its own event
    loop, distinct from pytest-asyncio's. Building the async engine outside
    that loop and reusing it inside crashes asyncpg ("attached to a different
    loop"). Setup therefore runs its own self-contained ``asyncio.run`` (fully
    disposed before returning), and the request-time engine is created lazily,
    on first use, from inside a dependency override — i.e. inside whatever
    loop TestClient itself is running on, exactly like the real ``lifespan``
    does for ``configure_runtime`` in production.
    """
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL, rate_limit_per_minute=1_000_000)

    async def _setup() -> None:
        sf = SessionFactory(settings)
        async with sf.session() as session:
            await reset_schema(session)
            session.add_all(
                [
                    TenantORM(
                        id=_TENANT_A, slug="member-a-tenant-a", name="Tenant A", status="active"
                    ),
                    TenantORM(
                        id=_TENANT_B, slug="member-a-tenant-b", name="Tenant B", status="active"
                    ),
                    UserORM(
                        id=_USER_ID,
                        email=_EMAIL,
                        password_hash=build_argon2_hasher().hash(_PASSWORD),
                        display_name="Member A Only",
                        active=True,
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    UserRoleORM(user_id=_USER_ID, role_name=ROLE_ADMIN),
                    TenantMembershipORM(
                        user_id=_USER_ID,
                        tenant_id=_TENANT_A,
                        role_name=ROLE_ADMIN,
                        active=True,
                        source="test",
                        version="1",
                    ),
                ]
            )
            await session.commit()
        await sf.dispose()

    asyncio.run(_setup())

    from scout.api import deps
    from scout.api.main import app

    state: dict[str, object] = {"sf": None, "root": None}

    def _lazy_factory() -> SessionFactory:
        sf = state["sf"]
        if sf is None:
            sf = SessionFactory(settings)
            state["sf"] = sf
            state["root"] = build_root(settings, sf)
        assert isinstance(sf, SessionFactory)
        return sf

    async def _real_session():
        sf = _lazy_factory()
        async with sf.session() as s:
            try:
                yield s
                await s.commit()
            except BaseException:
                await s.rollback()
                raise

    def _real_root():
        _lazy_factory()
        return state["root"]

    app.dependency_overrides[deps.get_settings] = lambda: settings
    app.dependency_overrides[deps.get_session] = _real_session
    app.dependency_overrides[deps.get_root] = _real_root

    with TestClient(app) as tc:
        yield tc, settings

    app.dependency_overrides.clear()


def _login(client: TestClient) -> str:
    resp = client.post("/v1/auth/login", json={"email": _EMAIL, "password": _PASSWORD})
    assert resp.status_code == 200, resp.text
    token: str = resp.json()["access_token"]
    return token


def test_member_tenant_is_allowed(client_and_session) -> None:
    client, settings = client_and_session
    token = _login(client)
    resp = client.get(
        "/v1/audit/events",
        headers={"Authorization": f"Bearer {token}", settings.tenant_header: _TENANT_A},
    )
    assert resp.status_code == 200, resp.text


def test_non_member_tenant_is_forbidden_not_silently_allowed(client_and_session) -> None:
    """The exact scenario the original audit reproduced as a live bypass:
    the same valid JWT, pointed at a tenant the user is not a member of,
    used to return 200. It must now return 403.
    """
    client, settings = client_and_session
    token = _login(client)
    resp = client.get(
        "/v1/audit/events",
        headers={"Authorization": f"Bearer {token}", settings.tenant_header: _TENANT_B},
    )
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == "forbidden"


def test_unauthenticated_request_is_401(client_and_session) -> None:
    client, settings = client_and_session
    resp = client.get(
        "/v1/audit/events",
        headers={settings.tenant_header: _TENANT_A},
    )
    assert resp.status_code == 401
