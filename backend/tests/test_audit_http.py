"""Audit read API (FAZ 015) — HTTP-level, no database.

Mirrors the FAZ 014 authz test harness: dependency overrides stand in for
composition root and BC-1 boundary; tokens are minted by the real
TokenService; the bearer/rate-limit path runs unmodified. The read surface is
admin-only and tenant-scoped; the trail is append-only (no write routes).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from scout.common.config import Settings
from scout.common.tenant import TenantContext
from scout.features.audit.domain import AuditEvent, AuditPage
from scout.features.audit.ports import AuditRepository
from scout.features.auth.roles import ROLE_ADMIN, ROLE_ANALYST, ROLE_LEAD, ROLE_SCOUT
from scout.features.auth.tokens import TokenService
from scout.shared import AuditEventId, TenantId

pytest.importorskip("httpx")

_TENANT_A = "11111111-1111-1111-1111-111111111111"
_TENANT_B = "22222222-2222-2222-2222-222222222222"
_KNOWN_TENANTS = {_TENANT_A, _TENANT_B}


def _event(tenant: str, actor: str, idx: int) -> AuditEvent:
    return AuditEvent(
        id=AuditEventId(),
        tenant_id=TenantId(tenant),
        actor=actor,
        action="decision.created",
        entity_type="decision",
        entity_id=uuid.uuid4(),
        after={"idx": idx},
        event_hash=uuid.uuid4().hex,
        created_at=datetime.now(UTC),
    )


class FakeAuditRepository(AuditRepository):
    def __init__(self, events: list[AuditEvent]) -> None:
        self._events = events

    async def record(self, event: AuditEvent) -> AuditEvent:
        raise AssertionError("audit is append-only over the API — record is not exposed")

    async def list(
        self,
        *,
        tenant_id: TenantId,
        action: str | None = None,
        entity_type: str | None = None,
        actor: str | None = None,
        limit: int,
        offset: int,
    ) -> AuditPage:
        items = [
            e
            for e in self._events
            if e.tenant_id == tenant_id
            and (action is None or e.action == action)
            and (entity_type is None or e.entity_type == entity_type)
            and (actor is None or e.actor == actor)
        ]
        return AuditPage(
            items=items[offset : offset + limit],
            total=len(items),
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )


class _FakeRoot:
    def __init__(self) -> None:
        self.events = [
            _event(_TENANT_A, "analyst-1", 1),
            _event(_TENANT_A, "lead-1", 2),
            _event(_TENANT_B, "analyst-9", 3),
        ]

    def audit(self, session: object) -> FakeAuditRepository:  # noqa: ARG002
        return FakeAuditRepository(self.events)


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
        ROLE_LEAD: ts.issue("lead-1", [ROLE_LEAD]),
        ROLE_ADMIN: ts.issue("admin-1", [ROLE_ADMIN]),
    }


def _headers(token: str, tenant: str | None = _TENANT_A) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant:
        headers["X-Tenant-Id"] = tenant
    return headers


def test_list_requires_token(client: TestClient) -> None:
    resp = client.get("/v1/audit/events", headers={})
    assert resp.status_code == 401


def test_list_forbidden_below_admin(client: TestClient, tokens: dict) -> None:
    for role in (ROLE_SCOUT, ROLE_ANALYST, ROLE_LEAD):
        resp = client.get("/v1/audit/events", headers=_headers(tokens[role]))
        assert resp.status_code == 403, role
        assert resp.json()["code"] == "FORBIDDEN"


def test_list_admin_ok_and_tenant_scoped(client: TestClient, tokens: dict) -> None:
    resp = client.get("/v1/audit/events", headers=_headers(tokens[ROLE_ADMIN]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2  # only tenant A's events
    assert all(item["actor"] != "analyst-9" for item in body["items"])
    assert body["items"][0]["event_hash"]
    assert body["items"][0]["created_at"]


def test_list_other_tenant_isolated(client: TestClient, tokens: dict) -> None:
    resp = client.get("/v1/audit/events", headers=_headers(tokens[ROLE_ADMIN], tenant=_TENANT_B))
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["actor"] == "analyst-9"


def test_list_filters(client: TestClient, tokens: dict) -> None:
    resp = client.get(
        "/v1/audit/events", headers=_headers(tokens[ROLE_ADMIN]), params={"actor": "lead-1"}
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["actor"] == "lead-1"


def test_list_unknown_tenant_rejected(client: TestClient, tokens: dict) -> None:
    resp = client.get("/v1/audit/events", headers=_headers(tokens[ROLE_ADMIN], tenant="nope"))
    assert resp.status_code == 404
    assert resp.json()["code"] == "TENANT_NOT_FOUND"


def test_audit_surface_is_append_only(client: TestClient, tokens: dict) -> None:
    resp = client.post("/v1/audit/events", headers=_headers(tokens[ROLE_ADMIN]), json={})
    assert resp.status_code == 405
