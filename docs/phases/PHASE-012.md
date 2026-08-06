# FAZ 012 — Identity, Organizations & Tenancy (BC-1)

**Status:** COMPLETE · **Date:** 2026-08-05
**Scope (ROADMAP):** incorporate the `backend/features/tenants` scaffold per
domain map BC-1, resolve the ADR-008 dual-session mandate, and land the tenant
boundary contract (SC_TENANT_HEADER → TenancyContext) with isolation tests.
**Prereqs:** FAZ 001 (charter) · FAZ 004/011 (ADRs, domain map) · **Next:** FAZ 013 (Authentication & Session Security)

---

## 1. Objective

Two actions promised by earlier phases: **ADR-008** mandated a single session
machinery decision at FAZ 012 (the sync tenant seam vs the async engine
stack), and **domain-map.md §7** required tenancy incorporation that keeps
BC-1 a pure upstream — tenant context enters via the header contract, no BC
reaches back. This phase chooses the session machinery, folds the tenant
scaffold into it, and proves the isolation mechanism by test (domain-map §5
rule 5, REQ-SEC-001 full data-level proof lands FAZ 14).

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-012-01 | Single session machinery = the **async stack** (ADR-012; supersedes ADR-008's coexistence clause, closes RISK-002) | R2026-010: async `AsyncSession`/`async_sessionmaker` + one startup engine + request-scoped sessions is the canonical FastAPI pattern; two web seams risk event-loop blocking and duplicate machinery |
| D-012-02 | One `Base`/metadata registry: `scout.common.db.Base` is the canonical shared-kernel seat; `infrastructure/db/session.py` re-exports it; the sync seam (`build_engine`/`session_factory`/`session_scope`/`sync_database_url`) is deleted | ADR-008 consequence (~) named `common.db` as the natural seat; a single `target_metadata` is required for Alembic (FAZ 016); verified: 15 tables on one Base |
| D-012-03 | Tenant feature folds into the async stack: async `TenantRepository` port, async `TenantUseCases`, async `SqlAlchemyTenantRepository(AsyncSession)` | Same persistence idioms as the decision engine (D-012-01); no production callers of the sync repo existed, so the rewrite cost was ~nil |
| D-012-04 | `resolve_tenant_context(repo, header)` is the BC-1 boundary function: missing/blank header → `TenantRequiredError` (400), unknown tenant → `NotFoundError` (404), valid → `TenantContext`; wrapped as FastAPI deps `get_session` + `get_tenant_context` in `api/deps.py` | domain-map §4 BC-1→all `OHS`; the mechanism any future route composes; pure function kept unit-testable |
| D-012-05 | User/role rows stay as-is (owning BC-1 conceptually); auth/hashing/RBAC remain FAZ 13/14 | Roadmap split is explicit; no scope bleed into authentication phases |
| D-012-06 | `psycopg[binary]` stays installed though the sync seam is gone | May serve Alembic/worker-local sync paths (FAZ 016/091); removing the web seam is the decision, not the driver |

## 3. Implementation

- **DECISIONS/ADR-012-single-async-session-machinery.md** (accepted; README
  index marks ADR-008 `superseded by ADR-012` — ADR-008 file itself untouched
  per immutability convention).
- **`scout/common/db.py`** — now only `Base` (naming convention) +
  `TimestampMixin` + `ProvenanceMixin`; sync engine/session/scope machinery
  removed.
- **`scout/infrastructure/db/session.py`** — re-exports the single `Base`;
  keeps `SessionFactory` (one async engine at startup, request-scoped
  `AsyncSession`).
- **`scout/features/tenants/*`** — `ports.py` (async methods),
  `application.py` (`TenantUseCases` async + `resolve_tenant_context`),
  `infrastructure.py` (`SqlAlchemyTenantRepository(TenantRepository)` bound to
  `AsyncSession`).
- **`scout/api/deps.py`** — new `get_session` (yield dependency) +
  `get_tenant_context` (BC-1 boundary: header → repo → `TenantContext`,
  400/404 translation) + `SessionDep`/`TenantContextDep` aliases.
- **`scout/common/config.py`** — `sync_database_url()` removed; database
  section comment now states ADR-012.
- **`docs/CONFIGURATION.md`** — `SC_DATABASE_URL` row rewritten for the
  single-machinery decision.

## 4. Validation

- Gates: ruff clean, mypy clean (36 files), **81 tests passed** (79 unit + 2
  integration), constitution `0 fail(s), 0 warn(s)`.
- New tests: `test_tenants_domain.py` (slug/validation/suspend-resume
  invariants, 8), `test_tenants_application.py` (use-cases on an in-memory
  async repo, 6), `test_tenants_context.py` (boundary contract, 5),
  `test_tenants_repository.py` (integration, 2, real PostgreSQL).
- **Live integration**: created dedicated DB `scout_test` in the dev stack;
  both repository tests passed against it (round-trip through the async
  machinery across sessions; slug uniqueness enforced at DB level).
- **Metadata unification proof**: importing `domain` + `features.tenants`
  models registers all **15 tables** on the single `Base` object (`tenants`,
  competitions, clubs, players, roles, decisions, users, …) — one
  `target_metadata` for FAZ 016.
- **Boundary contract proof (isolation mechanism)**: `resolve_tenant_context`
  — no/blank header → 400, unknown tenant → 404, valid → `TenantContext`;
  trash blocks reaching BC-1 internals.
- **App smoke**: TestClient boot OK (`/health/live` 200; `/health/ready`
  degraded with db/redis ok, model `ProgrammingError` because dev DB has 0
  tables — pre-existing, schema management is FAZ 016, no regression).

### Issues found during VALIDATE
1. Integration fixture used `session.run_sync(CreateAll)` — the documented
   asyncio pattern is `connection.run_sync(...)`; fixed before the live run.
2. `SqlAlchemyTenantRepository` failed mypy arg-type against the port until it
   explicitly `implements TenantRepository`; fixed (contracts should be
   explicit).
3. An unused-local lint in the repository test (F841); removed.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-012-01 | "Isolation" here proves the **mechanism** (header→context, 400/404), not cross-tenant **data** blocking — no tenant-scoped data tables exist yet | Stated honestly; REQ-SEC-001 data-level proof (SM-08) is FAZ 14 when tenant-scoped features land; mechanism and tests are the foundation it stands on |
| SR-012-02 | Unit tests pin the header contract but the FastAPI dependency (`get_tenant_context`) has no route to exercise it over HTTP | The route wiring is API-milestone territory; the dependency is ready and the decoding is identical to `authorize_token`'s pattern; covered indirectly at import/boot |
| SR-012-03 | Deleting the sync seam leaves `psycopg[binary]` nominally unused | Kept deliberately (D-012-06): Alembic/worker compatibility; documented in ADR-012 |
| SR-012-04 | ADR-008's file still reads "accepted" while the index calls it superseded | Correct per the ADR discipline: accepted ADRs are never edited; the lifecycle is carried by the index (ADR Nygard/MADR note) |
| SR-012-05 | `SessionFactory._context` is vestigial and unused | Pre-existing; flagged for cleanup when worker infra lands, not churned now |

## 6. Risk Impact

- **RISK-002 (session duality) closed** by ADR-012.
- Removes: dual-machinery drift (two Bases, two engines), event-loop-blocking
  sync path in the async web app, migrate-time metadata ambiguity (single
  `target_metadata` for FAZ 016).
- Adds no new risks. `TenantRequiredError`/`NotFoundError` flows unchanged to
  consumers; BC-1 remains a pure upstream (domain-map §7 respected).

## 7. Artifacts

- `DECISIONS/ADR-012-single-async-session-machinery.md`, `DECISIONS/README.md`
  (index lifecycle), research **R2026-010** (logged before implementation).
- Code: `scout/common/db.py`, `scout/infrastructure/db/session.py`,
  `scout/features/tenants/{ports,application,infrastructure}.py`,
  `scout/api/deps.py`, `scout/common/config.py`.
- Tests: `test_tenants_domain.py`, `test_tenants_application.py`,
  `test_tenants_context.py`, `test_tenants_repository.py`
  (integration), `test_config.py` (async-only driver test).
- Docs: `docs/CONFIGURATION.md`.