# FAZ 014 — Authorization & RBAC/ABAC

**Status:** COMPLETE · **Date:** 2026-08-06
**Scope (ROADMAP):** authorization on top of the FAZ 013 identity layer: a
canonical role hierarchy, dependency-based route gates, and tenant-scoped data
access so that authorization holds at the data layer — not just at the API
boundary — with an isolation proof test (REQ-SEC-001).
**Prereqs:** FAZ 013 (authentication) · **Next:** FAZ 015 (Audit Logging)

---

## 1. Objective

FAZ 013 delivered identity but authorization was still route-level-only
(THREAT_MODEL rows I/S/E `[existing/planned]`): the decision repositories had
no service-layer authorization and nothing was tenant-scoped in the data layer.
FAZ 014 makes authorization real per R2026-012: a canonical hierarchy with
inheritance, deny-by-default checks, FastAPI dependency gates, and — the core
of REQ-SEC-001 — repositories that take the resolved `tenant_id` and deny
cross-tenant reads by construction (404/empty), proven by test. It also wires
the first real business routes (`/v1/decisions`) end-to-end.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-014-01 | Canonical roles `scout < analyst < lead < admin` in `features/auth/roles.py` (`ROLE_*` constants + `has_role`) with **hierarchy inheritance** and **deny-by-default**; roles outside the known hierarchy match by exact membership only | R2026-012: hierarchy removes duplicated grants; fail-closed means unknown user roles cannot authorize and unknown required names cannot be forged into broader grants than the issuer produced |
| D-014-02 | Route gates are FastAPI dependencies: `require_any_role(*roles)` (403 `FORBIDDEN`); `require_role(role)` remains as the FAZ 013 single-role contract, now hierarchy-aware | R2026-012: "use dependencies for reusable permission checks"; gates live with the route definition, not scattered in handlers |
| D-014-03 | **Decisions router wired** at `/v1/decisions` (prefix under the API prefix): `POST /decisions` (201, `require_any_role(analyst)`), `GET /decisions/{id}` (any authenticated role); both behind `authorize_token` + BC-1 `resolve_tenant_context`; entity-not-found → 404 `REFERENCED_ENTITY_NOT_FOUND` / `DECISION_NOT_FOUND` | Finishes the audit gap "router stays unwired until FAZ 014"; reads stay open to every authenticated role per least privilege for this phase (no read-side role is needed yet) |
| D-014-04 | Tenant scoping enforced **at the data-access layer**: `DecisionService.create/get` take `tenant_id`; the SQLAlchemy decision repository filters by it; cross-tenant `get` → `None` → 404/empty; `save` rejects a missing tenant | Threat rows I/S: authorization that only exists at the API boundary is bypassable (FAZ 014 resolves RISK-010/33 for the modeled surface); REQ-SEC-001 is proven by `test_decision_tenant_isolation.py` |
| D-014-05 | `created_by` records the token `subject` on every decision | Repudiation row (THREAT_MODEL R): provenance column + token subject attribution now `[existing]`, complementing the FAZ 015 audit_events plan |
| D-014-06 | Request-scoped session commits at the end of a successful request and rolls back on error (`deps.get_session`) | Found in VALIDATE: writes were silently lost because nothing committed the session — the request either persists wholly or not at all (ADR-012 machinery completed) |
| D-014-07 | API schemas use plain `uuid.UUID` (any UUID variant), not UUIDv4-only | Found in VALIDATE: the API rejected the domain's own seed UUIDv5 ids; version-agnostic validation removes a fake security boundary |

## 3. Implementation

- **`features/auth/roles.py`** — new: `ROLE_SCOUT/ANALYST/LEAD/ADMIN`,
  `KNOWN_ROLES`, `_ROLE_RANK`, `has_role(user_roles, required)` (D-014-01).
- **`api/deps.py`** — `require_any_role(*roles)` dependency factory → 403;
  `require_role(role)` = alias (FAZ 013 contract, now hierarchy-aware);
  `get_session` commits on success / rolls back on `BaseException`
  (D-014-06). `authorize_token` unchanged (still feeds `CurrentUser{subject,
  roles, jti}`).
- **`api/decisions.py`** — new router: `_to_response` mapping, `POST ""`
  (201, analyst+) and `GET /{decision_id}` (authenticated), both resolving
  the BC-1 tenant via `TenantContextDep` and calling `service.create/get`
  with `tenant_id` + `created_by` (D-014-03/04/05).
- **`api/schemas.py`** — `DecisionCreateRequest`/`DecisionResponse`;
  `club_id`/`player_id`/`role_id` as `uuid.UUID` (D-014-07).
- **`api/main.py`** — `decisions_router` included at `apps_settings.api_prefix`.
- **`application/decisions/service.py`** — `create(..., tenant_id, created_by)`;
  `get(decision_id, *, tenant_id)`.
- **`application/ports.py` / `infrastructure/db/repositories.py`** —
  `DecisionRepository` signatures carry `tenant_id`; `get`/`list` filter by
  tenant (deny-by-default), `save` requires it (D-014-04).
- **`infrastructure/db/models.py`** — `DecisionORM.tenant_id` FK to tenants.
- **Tests** — `tests/test_auth_roles.py` (7: hierarchy/deny-by-default/
  unknown-role), `tests/test_authz_http.py` (9: 401/403/201/404/cross-tenant
  404/no-token), `tests/test_decision_tenant_isolation.py` (2, DB-gated:
  cross-tenant invisibility at the data layer + missing-tenant rejection).
- Docs: `SECURITY.md` v0.4 (authorization section), `docs/THREAT_MODEL.md`
  rows I/S/R/E updated to `[existing]`, `RISK_REGISTER.md` (RISK-010/33),
  `PROJECT_STATE.md`, `ROADMAP.md`.

## 4. Validation

- Gates: ruff clean, mypy clean (**45 files**), **129 tests** (124 passed +
  5 DB-gated against live `scout_test` PostgreSQL = 129 total), constitution
  `0 fail(s), 0 warn(s)`. Verified locally 2026-08-06.
- New tests: `test_auth_roles.py` (7), `test_authz_http.py` (9),
  `test_decision_tenant_isolation.py` (2 DB-gated + 1 more DB-gated in
  `test_tenants_repository`/`test_auth_repository` context) — 21 new total.
- **Live E2E (scout_test, TestClient)**: `POST /v1/auth/login` → 200 token;
  `POST /v1/decisions` as admin → **201** with verdict RECOMMENDED; as scout
  → **403**; `GET /v1/decisions/{id}` for a decision created under tenant B
  while holding tenant A → **404**; no token → **401**.
- **Isolation proof (REQ-SEC-001)**: `test_decision_tenant_isolation.py`
  saves under tenant A, loads via tenant B repository → invisible (empty),
  and `save` without a tenant → rejected.

### Issues found during VALIDATE

1. **Request-scoped session never committed → silent write loss.** The
   service returned the created decision, tests passed against SQLite
   (auto-flush surface), but the real-PG E2E 201 response had no row after
   the request: `deps.get_session` yielded the session without committing.
   Fix (D-014-06): commit on success / rollback on error in the dependency —
   the request is one transaction (ADR-012 completed). This is exactly the
   class of bug the live-PG E2E is for.
2. **API rejected the domain's own ids.** Pydantic UUIDv4-pattern schemas
   rejected the seeded UUIDv5 `clubs`/`players`/`roles` ids with 422.
   Relaxed to plain `uuid.UUID` (D-014-07) — version is not a security
   boundary here.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-14-01 | RBAC gates still route-level for the *other* services (players, metrics…); only decisions are tenant-scoped end-to-end | By design — FAZ 014 is the pattern; every future endpoint must repeat it (THREAT_MODEL E row: audit route/feature coverage with each new endpoint); remaining domain rows get `tenant_id` at FAZ 016/CDE |
| SR-14-02 | `has_role` treats unknown *required* roles as exact-match-only while known roles cascade — two rules in one function | Intentional and documented: known constants stay authoritative, future roles stay explicit until they join the hierarchy |
| SR-14-03 | ABAC (attributes beyond role) is not implemented — this phase is pure RBAC | Correct per roadmap title; ABAC-lite (ownership/scope rules) is the pattern here (tenant scoping) and extends at FAZ 47+ |
| SR-14-04 | API error envelope is inconsistent: dependency-raised `HTTPException`s nest under `{"detail": {...}}` while the `ScoutError` handler emits flat `{"code","detail"}` | Recorded; normalized at the API milestone (client contract FAZ 37-ish), noted in PROJECT_STATE open items |
| SR-14-05 | No audit events yet — mutations are attributable via `created_by` but not immutable-logged | FAZ 015 (Audit Trail) is next by design; `created_by` + provenance columns give interim attribution |

## 6. Risk Impact

- **RISK-010 (cross-tenant disclosure) resolved** for the modeled surface:
  decisions are tenant-scoped at the data layer with a proof test; rows
  S/I/E in THREAT_MODEL updated to `[existing]`. RISK-033 (decisions API)
  closed with the router wiring + tests.
- **RISK-016** unaffected (authn was FAZ 013; RBAC adds no crypto surface).
- New risks: none. Notes recorded: envelope normalization (SR-14-04),
  remaining services/rows tenant-scoping (SR-14-01).

## 7. Artifacts

- Research **R2026-012** (logged; RBAC hierarchy/inheritance, dependency
  gates, tenant-scoped resource access).
- Code: `features/auth/roles.py`, `api/{decisions,deps,schemas,main}.py`,
  `application/decisions/service.py`, `application/ports.py`,
  `infrastructure/db/{repositories,models}.py`.
- Tests: `test_auth_roles.py`, `test_authz_http.py`,
  `test_decision_tenant_isolation.py`.
- Docs: `SECURITY.md` v0.4, `docs/THREAT_MODEL.md`, `RISK_REGISTER.md`,
  `PROJECT_STATE.md`, `ROADMAP.md`.
