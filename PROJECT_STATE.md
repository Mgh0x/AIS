# PROJECT_STATE

> Updated every phase. Source of truth for "what exists and what is checked out".
> Phase reports live in `docs/phases/`.

- **Project**: SCOUT — AI-powered Football Recruitment Operating System
- **Location**: `C:\Projects\SCOUT` · **Git**: initial commit `0751d08` made 2026-08-06, pushed to `origin/master` (`https://github.com/Mgh0x/AIS`, public repo — RISK-033)
- **Charter**: `docs/charter.md` (v0.1, ratified FAZ 001)
- **Current phase**: **FAZ 021 (Open Data Ingestion Contract) complete.**
  Next: FAZ 022 (StatsBomb Open Data Adapter). Report:
  `docs/phases/PHASE-021.md`. FAZ 021 delivered the named license-checked
  source (StatsBomb Open Data, research R2026-021 — the repo's LICENSE.pdf is a
  custom user agreement, commercial/export axes unverified and fail-closed;
  Wyscout CC BY 4.0 recorded as the clean option; OpenLigaDB rejected for no
  explicit license), the ingestion boundary (`IngestionService` + pure domain
  state machine + run ledger + capability register with zero-vs-unknown
  semantics), a concrete `ProviderAdapterPort` implementation
  (`LocalArtifactAdapter`) and an E2E proof of one raw payload through the
  existing licensing gate + WORM manifest with a real SHA-256. Migration `0015`
  adds `ingestion_runs` + `dataset_capabilities`; additive only, satisfying the
  row-21 rollback criterion.
- **Current implementation head**: Alembic `0015` (0001-0015, plus the
  historical `420121374128` revision); 37 application tables plus
  `alembic_version`, including tenant memberships, server-side sessions, raw
  manifests (DB-level WORM-protected as of `0009`), `pg_trgm` search indexes
  (`0010`), a non-owning `scout_app` application role (`0011`) that cannot
  `ALTER`/`DISABLE TRIGGER` on WORM tables, provenance history (`0013`),
  club-country consistency (`0014`), and the FAZ 021 ingestion tables (`0015`).
  `SC_DATABASE_URL` (app) and
  `SC_MIGRATION_DATABASE_URL` (owner, used by Alembic) are now split; see
  `.env.example`. The seed is deterministic and idempotent on an
  already-seeded DB, and now also populates the StatsBomb dataset capability
  register (4 PROVIDED + 4 NOT_PROVIDED, counts NULL = "available, not yet
  counted").
- **Last verified gate (FAZ 020.1, personally executed against commit
  `0751d08` and this phase's own fix commits)**: PostgreSQL suite **264
  passed**, 0 skipped, 0 failed against real PostgreSQL (exact command/env in
  `docs/audits/PHASE-020-1-CI-VALIDATION.md`); Ruff clean on
  `src tests scripts migrations`; mypy clean on 62 files (61 + the new
  `ingestion_ports.py` design-contract module); constitution `0 fail(s), 0
  warn(s)`; `alembic check` clean at head `0014`, verified both against the
  reused `scout_test` database and a from-empty disposable database. The
  suite still emits one upstream Starlette/httpx deprecation warning
  (P2-06 tracked). **Hosted GitHub Actions**: see
  `docs/audits/PHASE-020-1-CI-VALIDATION.md` for the exact run-by-run result
  — do not assume green from the workflow file's existence alone.
- **Last verified gate (FAZ 021, executed this phase)**: PostgreSQL suite
  **326 passed** (282 unit + 44 integration) against real PostgreSQL with the
  owner/app role split; **coverage 84.39%** branch vs the 82% CI floor
  (`make coverage`); Ruff clean + formatted on `src tests scripts migrations`;
  mypy strict clean on **80 source files**; constitution `0 fail(s), 0
  warn(s)`; `alembic check` clean at head `0015` verified on a from-scratch
  migrated schema (dev `scout` DB still at `0014` until the next `make
  migrate`). One pre-existing upstream Starlette/httpx deprecation warning
  (P2-06 tracked).
  **Role-dependence found during independent re-verification (same day):**
  `test_manifest_registry_remains_worm_after_faz21` was silently sensitive to
  which role the suite connects as. `UPDATE raw_manifests` is refused either
  way, but by a different layer: as `scout_app` (what CI and production use)
  the GRANT check rejects it first — SQLSTATE 42501, surfacing as
  `ProgrammingError`, with the WORM trigger never reached; as the table owner
  (a common local setup) the privilege check passes and the trigger fires
  instead — SQLSTATE 55000, surfacing as a plain `DBAPIError`. The original
  assertion covered only the first, so the suite reported 326 passed under CI's
  role and 325 passed / 1 failed under an owner-role run. The test now asserts
  the refusal and accepts either sqlstate, pinned to those two known causes so
  an unrelated `DBAPIError` still fails it — the security property being proven
  is that the manifest cannot be rewritten *regardless of role*, which is what
  should have been asserted from the start. Re-verified **326 passed in both
  role modes**. WORM protection itself was correct throughout; only the test's
  expectation was environment-dependent.
- **Security changes in remediation**: authenticated tenant memberships,
  platform-admin-only global provenance routes, server-side session revocation,
  login throttling, CORS middleware, purpose-aware licensing checks, model
  registry IDs, decision context, raw manifests, metric scope filtering and
  database range checks.
- **Foundation audit (2026-08-06, user-requested)**: deep-audit of phases
  01–13 — 5 gaps found and fixed (broken api/decisions.py rewritten against
  real DecisionService via `RootDep`; CONFIGURATION.md +5 rows; ARCHITECTURE.md
  + README + Makefile corrections); constitution/ADR/risk/threat/env checks
  all verified-clean; report: `docs/audits/FOUNDATION-AUDIT-001.md`.
- **Acceptance policy (user directive 2026-08-04)**: external independent
  acceptance is **waived**; phases continue in order **until the user says stop**.
  In-phase validation (INSPECT/RESEARCH/PLAN/IMPLEMENT/VALIDATE/SELF-REVIEW/REPORT)
  remains binding.

## Constitution gates (FAZ 003–020 remediation)
`make constitution` = `constitution_check.py` (R1–R7, machine-checkable) +
`ruff check` (clean) + `mypy --strict` (clean: **80 files** — 62 before the
FAZ 020.1 repositories split, see ADR-023; FAZ 021 adds the ingestion domain +
application + infrastructure modules).
Tests via `make test` (`uv run pytest`, **326 passed** with
`SC_TEST_DATABASE_URL` + `SC_MIGRATION_DATABASE_URL` set; DB-gated tests are no
longer intentionally skipped in the PostgreSQL validation run). `make coverage`
runs the same suite with
branch coverage against the `fail_under` floor (82%; real figure **84.39%**)
— this is what CI runs, so coverage cannot silently erode.
R5 (magic numbers) is warn-only; debt tracked RISK-015.
R7 (FAZ 009): `.env.example` SC_ keys must map to Settings fields (FAIL) and
every field must be documented there (WARN) — AST-based, verified both ways.
Canonical toolchain: **uv** (`backend/.python-version` 3.12, `uv.lock`).
pre-commit local hooks: constitution gates + ruff + mypy + pytest.
CI (FAZ 007 remediation): `.github/workflows/quality-gates.yml` provisions
PostgreSQL, runs the full gates and database suite, builds distributions and
runs a dependency audit. Branch protection still requires repository settings
verification when the uncommitted tree is published.

## Canonical layout (FAZ 002 — resolves RISK-001)

```
C:\Projects\SCOUT\
├── backend\                # single canonical Python package root
│   ├── pyproject.toml      # merged, pip -e "backend[dev]"
│   ├── Dockerfile          # uvicorn scout.api.main:app
│   └── src\scout\
│       ├── common\         # config (SC_), db, errors, ids, logging, tenant
│       ├── shared\         # typed ids, SourceVersion, Percentage, MetricKey, errors
│       ├── domain\         # players+clubs, competitions, roles, metrics, decisions
│       ├── application\    # ports, ml_ports, decisions/ (service + pipeline)
│       ├── infrastructure\ # db/ (async session, models, repositories, seed), ml/, llm/
│       ├── features\tenants\  # Tenant domain + ports + async use-cases + async repo
│       ├── features\auth\     # User domain, Argon2 hasher, TokenService, login, user repo
│       └── api\            # main.py (health, auth + decisions routers), deps.py (auth/tenant deps, commit-on-success session), schemas.py
│   ├── migrations\         # Alembic (FAZ 016): 0001 initial schema, 0002 audit WORM triggers; env.py URL from Settings
│   └── tests\              # unit/http + DB-gated integration (SC_TEST_DATABASE_URL)
├── docs\  Makefile  docker-compose.yml  .env.example  .gitignore  README.md
```

Dual-layout (RISK-001) **resolved**: decision foundation merged into `backend/`;
root `src/` and root `pyproject.toml` removed. Root (`uv`-based Makefile) + `pip`
dev install both verified. Session machinery unified at FAZ 012 (ADR-012:
single async stack — tenants now use the same async sessions as the engine).

## Local infrastructure (FAZ 008)
`docker compose up -d --wait` starts the full dev stack (9 services, 5 named
volumes, 3 one-shot inits). Endpoints: postgres:5432, redis:6379, MinIO:9000
(console 9001), MLflow:5000, OTel:4317/4318 (metrics 8889), Prometheus:9090,
Grafana:3001. MinIO buckets `scout-raw` + `mlflow-artifacts` created on first up.
MLflow backend = postgres db `mlflow`, artifacts = MinIO (`scout-mlflow:local`
image adds psycopg2-binary + boto3). Makefile: `up`/`down`/`infra-ps`/`infra-logs`.
Dev-only creds (scout/scout-*). Config: `SC_OBJECT_STORE_*`,
`SC_MODEL_REGISTRY_URI=http://localhost:5000`, `SC_OTEL_EXPORTER_OTLP_ENDPOINT`.

## Configuration (FAZ 009)
Canonical: `backend/src/scout/common/config.py` (one `Settings`, `SC_` prefix).
`.env` anchored to repo root (CWD-independent); precedence env > .env > defaults.
Secrets `SecretStr` (masked in JSON dumps); production rejects placeholders at
startup; `SC_JWT_SECRET` ≥32 bytes enforced everywhere. `docs/CONFIGURATION.md`
documents all 31 vars (type/default/secret). `SC_ENV` is retired → `SC_ENVIRONMENT`.
Complex env values (e.g. CORS origins) must be JSON arrays.

## Validated inventory (as of FAZ 002)

### A. Backend monorepo package (`backend/src/scout/`, canonical)
Decision foundation (domain/application/infrastructure/ml/llm), reference and
identity contexts, tenant memberships, authentication sessions, audit,
provenance/raw-manifest services and FastAPI routes. `backend/pyproject.toml`
and `uv.lock` are the canonical toolchain; `SC_` configuration is centralized
in `scout/common/config.py`.

### B. Design docs (this effort)
- `docs/01-architecture.md`..`06-tradeoffs.md`, `docs/charter.md`, phase reports `docs/phases/`.

## Verified at last gate (FAZ 021)
- Full source/test/migration Ruff gate: clean (and `ruff format`-consistent).
- `mypy --strict`: clean on 80 source files.
- Migration chain: clean upgrade from empty and `alembic check` with no drift
  at head `0015` (proven by `tests/integration/test_migrations.py` against a
  from-scratch schema).
- Real PostgreSQL suite: 326 passed (282 unit + 44 integration), coverage
  84.39% branch vs the 82% CI floor.
- FAZ 021 E2E: one raw payload from the seeded, license-checked
  `statsbomb-open-data` dataset flows through `assert_ingest_allowed` and
  lands in the WORM `raw_manifests` table with a real SHA-256; duplicate
  re-ingest is a no-op; changed bytes under the same key are refused
  (provider version is identity); blocked dataset → `LICENSE_DENIED` with no
  bytes written; `raw_manifests` still rejects a direct UPDATE afterwards.
- Real API probes (FAZ 020): unbound tenant denied, CORS preflight succeeds,
  logout revokes the server-side session, real HTTP decision-creation and
  provenance routes verified end-to-end (RISK-031).
- Git: initial commit `0751d08` exists (2026-08-07) and was pushed; branch
  protection verification is still a release-process item.

## Known open items (blocking or explicitly deferred)
- Tenant membership is now enforced for current routes, but every future
  tenant-owned table and object-store path must carry the same boundary.
- The licensing gate now evaluates declared purposes, and FAZ 021 proved one
  raw payload end-to-end through the gate + WORM manifest with a real
  checksum; the **real StatsBomb network adapter** (with canonical
  event/appearance grain per ADR-021 and re-verified commercial/export terms)
  is FAZ 022, and the **object lake** (immutable distribution enforcement)
  is FAZ 023.
- Audit chain-head signing/anchoring, external WORM ownership and security-event
  coverage remain required before production audit claims.
- Golden records, full point-in-time event joins, competition/team temporal
  modeling and model governance remain Phase 21+ work (REQ-DATA-003, FAZ 030+).
- Git remote, branch protection and a live CI run remain outstanding because
  the repository has no remote yet — a process step, not a code blocker.
- MinIO image pinned to the last Docker Hub tag (archived upstream); upgrade path
  via dl.min.io/Quay documented in R2026-005.
- Observability wiring (app → OTel → Prometheus) landed at FAZ 010 (spans +
  metrics E2E-validated); Grafana/Prometheus dashboards for the new metrics not
  yet provisioned (SR-010-04). Backend does not yet consume MinIO/Redis/MLflow
  from code (config only).
- Dual session machinery **resolved at FAZ 012** (ADR-012: single async stack);
  `scout.common.db` hosts the unified Base/mixins; sync `session_scope` seam
  removed; relationship with Celery workers (sync path if needed) deferred.
- Dev DB `scout` is still migrated to head `0014`; the test DB `scout_test` is
  re-provisioned by the integration suite at head `0015`. Running
  `make migrate` brings `scout` to head `0015` (additive: the chain builds 37
  application tables plus `alembic_version`); `make seed-sample`
  populates reference data, the default tenant membership, the registry and
  the StatsBomb capability register. `alembic check` is the drift gate.
  Readiness reports model degraded until a registry record exists.
- Env secret default is a placeholder (`change-me-in-production-0123456789abcdef`) — production guard enforces replacement; secret manager integration deferred (FAZ 97).
