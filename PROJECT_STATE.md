# PROJECT_STATE

> Updated every phase. Source of truth for "what exists and what is checked out".
> Phase reports live in `docs/phases/`.

- **Project**: SCOUT — AI-powered Football Recruitment Operating System
- **Location**: `C:\Projects\SCOUT` · **Git**: initial commit `0751d08` made 2026-08-06, pushed to `origin/master` (`https://github.com/Mgh0x/AIS`, public repo — RISK-033)
- **Charter**: `docs/charter.md` (v0.1, ratified FAZ 001)
- **Current phase**: **FAZ 020.1 (final reconciliation and CI validation)
  complete. FAZ 021 has NOT started.** An earlier edit to this file (between
  sessions) prematurely declared "FAZ 020 complete, FAZ 021 in progress" —
  corrected here because, at the time that claim was written, hosted GitHub
  CI for the published commit had not been checked and was in fact **failing
  on 3 of 4 jobs** (Gitleaks, Trivy, dependency audit — all now fixed and
  re-verified, see `docs/audits/PHASE-020-1-CI-VALIDATION.md`), and the
  Phase 20/21 P0 circularity (some P0 items implicitly required Phase 21
  implementation work to close) had not been resolved. Both are now
  addressed: CI fixes verified locally and pushed; the circularity is
  resolved in `docs/audits/PHASE-020-1-FINAL-GATE.md` §6-7 by separating
  Phase-20-required *design contracts* (ADR-021 canonical event/appearance
  grain, ADR-022 point-in-time/temporal-leakage rules, a provider-adapter
  Protocol with no implementation) from genuinely Phase-21-scoped
  *implementation* work (a real StatsBomb adapter, canonical event schema
  code) — Phase 20 now requires and has the former, not the latter.
  **See `docs/audits/PHASE-020-1-FINAL-GATE.md` for the explicit GO/NO-GO.**
- **Current implementation head**: Alembic `0014` (0001-0014, plus the
  historical `420121374128` revision); 34 application tables plus
  `alembic_version`, including tenant memberships, server-side sessions, raw
  manifests (DB-level WORM-protected as of `0009`), `pg_trgm` search indexes
  (`0010`), and a non-owning `scout_app` application role (`0011`) that cannot
  `ALTER`/`DISABLE TRIGGER` on WORM tables — closing the previously
  live-reproducible audit-tampering bypass. `SC_DATABASE_URL` (app) and
  `SC_MIGRATION_DATABASE_URL` (owner, used by Alembic) are now split; see
  `.env.example`. The seed is deterministic and idempotent on an
  already-seeded DB.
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
`ruff check` (clean) + `mypy --strict` (clean: **72 files** — 62 before the
FAZ 020.1 repositories split; see ADR-023).
Tests via `make test` (`uv run pytest`, **264 passed** with
`SC_TEST_DATABASE_URL` set; DB-gated tests are no longer intentionally skipped
in the PostgreSQL validation run). `make coverage` runs the same suite with
branch coverage against the `fail_under` floor (82%; real figure **83.27%**)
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

## Verified at last gate (FAZ 020 remediation)
- Full source/test/migration Ruff gate: clean.
- `mypy --strict`: clean on 61 source files.
- Migration chain: clean upgrade from empty, downgrade to base, upgrade again,
  and `alembic check` with no drift.
- Real PostgreSQL suite: 264 passed.
- Real API probes: unbound tenant denied, CORS preflight succeeds, logout
  revokes the server-side session, real HTTP decision-creation and
  provenance routes verified end-to-end (RISK-031).
- Git: initial commit `0751d08` exists (2026-08-07); still no remote or branch
  protection and no live CI run — release-process items, not code blockers.

## Known open items (blocking or explicitly deferred)
- Tenant membership is now enforced for current routes, but every future
  tenant-owned table and object-store path must carry the same boundary.
- The licensing gate now evaluates declared purposes, but legal review and
  provider adapters must still prove immutable distribution manifests before
  any external bytes are ingested — FAZ 021-023 (this phase defines the
  contract; FAZ 022 adapts StatsBomb; FAZ 023 writes into the object lake).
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
- Dev DB `scout` and test DB `scout_test` are migrated to head `0014`: the
  chain builds 34 application tables plus `alembic_version`; `make seed-sample`
  populates reference data, the default tenant membership and the registry.
  `alembic check` is the drift gate. Readiness reports model degraded until a
  registry record exists.
- Env secret default is a placeholder (`change-me-in-production-0123456789abcdef`) — production guard enforces replacement; secret manager integration deferred (FAZ 97).
