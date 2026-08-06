"""Decisions route authorization (FAZ 014) — HTTP-level, no database.

FastAPI dependency overrides stand in for the composition root
(`get_root`, `get_session`) and the BC-1 boundary (`get_tenant_context`
mirrors the real header semantics: missing -> 400, unknown -> 404), while
tokens are minted by the real ``TokenService`` and the FAZ 013
bearer/rate-limit path runs unmodified over the wire.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from scout.common.config import Settings
from scout.common.tenant import TenantContext
from scout.domain.decisions.entities import Decision, DecisionOptions, DecisionScoreResult, Verdict
from scout.features.auth.roles import ROLE_ADMIN, ROLE_ANALYST, ROLE_SCOUT
from scout.features.auth.tokens import TokenService
from scout.shared import ClubId, DecisionId, PlayerId, RoleId, TenantId

pytest.importorskip("httpx")

_TENANT_A = "11111111-1111-1111-1111-111111111111"
_TENANT_B = "22222222-2222-2222-2222-222222222222"
_TENANT_A_UUID = uuid.UUID(_TENANT_A)
_KNOWN_TENANTS = {_TENANT_A, _TENANT_B}


def _decision(tenant: str, created_by: str = "analyst-1") -> Decision:
    result = DecisionScoreResult(
        verdict=Verdict.RECOMMENDED,
        score=0.72,
        probability=0.71,
        confidence=0.8,
        ci_low=0.62,
        ci_high=0.8,
        rules_component=0.9,
        model_component=0.5,
        model_version="m1",
        training_version="t1",
        data_quality="B",
    )
    return Decision(
        id=DecisionId(),
        club_id=ClubId(),
        player_id=PlayerId(),
        role_id=RoleId(),
        result=result,
        tenant_id=TenantId(tenant),
        created_by=created_by,
    )


class FakeDecisionService:
    async def get_by_idempotency_key(self, key: str, *, tenant_id: TenantId) -> Decision | None:
        return None

    async def create(
        self,
        *,
        club_id: ClubId,
        player_id: PlayerId,
        role_id: RoleId,
        season: int,
        options: DecisionOptions,
        tenant_id: TenantId,
        created_by: str,
        context: object | None = None,
        idempotency_key: str | None = None,
    ) -> Decision:
        return _decision(tenant_id.value, created_by)

    async def get(self, decision_id: DecisionId, *, tenant_id: TenantId) -> Decision | None:
        if tenant_id.value != _TENANT_A_UUID:
            return None
        decision = _decision(tenant_id.value)
        decision.id = decision_id
        return decision


class _FakeRoot:
    async def service(
        self, session: object, model_version: str | None = None
    ) -> FakeDecisionService:  # noqa: ARG002
        return FakeDecisionService()

    def audit(self, session: object) -> FakeAuditService:  # noqa: ARG002
        return FakeAuditService()


class FakeAuditService:
    async def record(self, **_: object) -> None:
        return None


@pytest.fixture
def client() -> TestClient:
    from scout.api import deps
    from scout.api.main import app

    def _rate_limited() -> Settings:
        return Settings(_env_file=None, rate_limit_per_minute=1_000_000)

    async def _fake_session() -> object:
        yield None

    def _tenant_factory(settings: Settings):
        async def _resolve_tenant(request: Request) -> TenantContext:
            header = request.headers.get(settings.tenant_header)
            if not header:
                raise HTTPException(
                    status_code=400,
                    detail={"code": "TENANT_REQUIRED", "detail": "tenant header required"},
                )
            if header not in _KNOWN_TENANTS:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "TENANT_NOT_FOUND", "detail": f"unknown tenant {header}"},
                )
            return TenantContext(tenant_id=header)

        return _resolve_tenant

    app.dependency_overrides[deps.get_settings] = _rate_limited
    app.dependency_overrides[deps.get_session] = _fake_session
    app.dependency_overrides[deps.get_tenant_context] = _tenant_factory(Settings(_env_file=None))
    app.dependency_overrides[deps.get_root] = lambda: _FakeRoot()

    with TestClient(app) as tc:
        yield tc

    app.dependency_overrides.clear()


@pytest.fixture()
def tokens() -> dict[str, str]:
    ts = TokenService(Settings(_env_file=None))
    return {
        ROLE_SCOUT: ts.issue("scout-1", [ROLE_SCOUT]),
        ROLE_ANALYST: ts.issue("analyst-1", [ROLE_ANALYST]),
        ROLE_ADMIN: ts.issue("admin-1", [ROLE_ADMIN]),
    }


def _headers(token: str, tenant: str | None = _TENANT_A) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant:
        headers["X-Tenant-Id"] = tenant
    return headers


def _body() -> dict:
    club = str(ClubId())
    return {
        "club_id": club,
        "player_id": str(ClubId()),
        "role_id": str(RoleId()),
        "season": 2026,
    }


def test_create_requires_token(client: TestClient) -> None:
    resp = client.post("/v1/decisions", headers=_headers(""), json=_body())
    assert resp.status_code == 401
    assert resp.json()["code"] == "unauthorized"


def test_get_requires_token(client: TestClient) -> None:
    resp = client.get("/v1/decisions/d325fa90-86c1-4ec7-abca-fac2e9d13ef0", headers={})
    assert resp.status_code == 401


def test_cors_preflight_and_request_id(client: TestClient) -> None:
    resp = client.options(
        "/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,x-tenant-id",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert resp.headers["x-request-id"]


def test_unknown_tenant_rejected(client: TestClient, tokens: dict) -> None:
    resp = client.get(
        "/v1/decisions/d325fa90-86c1-4ec7-abca-fac2e9d13ef0",
        headers=_headers(tokens[ROLE_ADMIN], tenant="nope"),
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "TENANT_NOT_FOUND"


def test_create_forbidden_for_scout(client: TestClient, tokens: dict) -> None:
    resp = client.post("/v1/decisions", headers=_headers(tokens[ROLE_SCOUT]), json=_body())
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


def test_create_allowed_for_analyst(client: TestClient, tokens: dict) -> None:
    resp = client.post("/v1/decisions", headers=_headers(tokens[ROLE_ANALYST]), json=_body())
    assert resp.status_code == 201
    assert resp.json()["verdict"] == "RECOMMENDED"


def test_create_allowed_for_lead(client: TestClient, tokens: dict) -> None:
    lead = TokenService(Settings(_env_file=None)).issue("lead-1", ["lead"])
    resp = client.post("/v1/decisions", headers=_headers(lead), json=_body())
    assert resp.status_code == 201


def test_admin_implies_analyst_on_create(client: TestClient, tokens: dict) -> None:
    resp = client.post("/v1/decisions", headers=_headers(tokens[ROLE_ADMIN]), json=_body())
    assert resp.status_code == 201


def test_get_same_tenant_ok(client: TestClient, tokens: dict) -> None:
    resp = client.get(
        "/v1/decisions/3905a04b-4bfd-4135-85df-25bfff443247",
        headers=_headers(tokens[ROLE_ANALYST]),
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == "3905a04b-4bfd-4135-85df-25bfff443247"


def test_cross_tenant_read_is_404(client: TestClient, tokens: dict) -> None:
    resp = client.get(
        "/v1/decisions/3905a04b-4bfd-4135-85df-25bfff443247",
        headers=_headers(tokens[ROLE_ANALYST], tenant=_TENANT_B),
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "DECISION_NOT_FOUND"
