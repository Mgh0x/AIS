"""Decision creation through the real, unfaked HTTP path (FAZ 020, H-013).

Every existing `/v1/decisions` HTTP test (`test_authz_http.py`) overrides
`get_session`/`get_root`/`get_tenant_context` with fakes and never touches
real PostgreSQL. This proves the actual product feature — the decision
pipeline — end to end: real login, real tenant-membership check, real
DecisionService, real repository, real Postgres persistence and read-back,
using the project's own deterministic seed data.

Same event-loop pattern as `test_tenant_membership_http.py`: TestClient runs
the ASGI app on its own loop, so the async engine is built lazily inside the
dependency override rather than in the (differently-looped) pytest fixture.
"""

from __future__ import annotations

import asyncio
import os

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from conftest import reset_schema
from scout.common.config import Settings
from scout.infrastructure.db.seed import (
    CLUB_ACADEMY,
    PLAYER_A,
    ROLE_WINGER,
    SEASON,
    TENANT_DEFAULT,
    seed,
)
from scout.infrastructure.db.session import SessionFactory
from scout.infrastructure.ml.wiring import build_root

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]

# The admin user seed() creates is only a member of TENANT_DEFAULT.
_TENANT_A = TENANT_DEFAULT
_UNKNOWN_TENANT = "aaaaaaa2-2222-4222-8222-222222222222"


@pytest.fixture
def client():
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL, rate_limit_per_minute=1_000_000)

    async def _setup() -> None:
        sf = SessionFactory(settings)
        async with sf.session() as session:
            await reset_schema(session)
            await seed(session)  # creates TENANT_DEFAULT, admin@scout.local, club/player/role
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
    resp = client.post(
        "/v1/auth/login", json={"email": "admin@scout.local", "password": "admin-dev-password"}
    )
    assert resp.status_code == 200, resp.text
    token: str = resp.json()["access_token"]
    return token


def test_create_and_read_decision_through_real_pipeline(client) -> None:
    tc, settings = client
    token = _login(tc)
    headers = {"Authorization": f"Bearer {token}", settings.tenant_header: _TENANT_A}

    create_resp = tc.post(
        "/v1/decisions",
        headers=headers,
        json={
            "club_id": str(CLUB_ACADEMY),
            "player_id": str(PLAYER_A),
            "role_id": str(ROLE_WINGER),
            "season": SEASON,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    body = create_resp.json()
    assert body["verdict"] in {"RECOMMENDED", "MONITOR", "AVOID", "INSUFFICIENT_DATA"}
    decision_id = body["id"]

    get_resp = tc.get(f"/v1/decisions/{decision_id}", headers=headers)
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["id"] == decision_id
    assert get_resp.json()["verdict"] == body["verdict"]


def test_cross_tenant_read_of_real_decision_is_404(client) -> None:
    tc, settings = client
    token = _login(tc)
    own_headers = {"Authorization": f"Bearer {token}", settings.tenant_header: _TENANT_A}

    create_resp = tc.post(
        "/v1/decisions",
        headers=own_headers,
        json={
            "club_id": str(CLUB_ACADEMY),
            "player_id": str(PLAYER_A),
            "role_id": str(ROLE_WINGER),
            "season": SEASON,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    decision_id = create_resp.json()["id"]

    # The admin's seeded membership is only to TENANT_DEFAULT (=_TENANT_A);
    # _UNKNOWN_TENANT doesn't exist at all, so this proves the boundary the
    # same way get_tenant_context does for any unknown/unauthorized tenant.
    other_headers = {
        "Authorization": f"Bearer {token}",
        settings.tenant_header: _UNKNOWN_TENANT,
    }
    get_resp = tc.get(f"/v1/decisions/{decision_id}", headers=other_headers)
    assert get_resp.status_code == 404
