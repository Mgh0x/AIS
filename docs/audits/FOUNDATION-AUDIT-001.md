# Foundation Audit 001 — Phases 01–13 (2026-08-06)

> Deep-audit of the foundation, requested by the user after FAZ 013. Scope:
> phase reports, ADR discipline, constitution checker, risk/threat model
> consistency, code/dependency hygiene, doc drift, tooling. Gate baseline at
> start: ruff + mypy (43 files) + 101 tests + constitution 0/0 — all green
> again at exit.

## Methods
- Read all phase reports `docs/phases/PHASE-001..013`, all ADRs, the
  constitution checker, threat model, risk register, CI + pre-commit configs,
  and the full `backend/src/scout/**` tree.
- Cross-checked claims (file paths, module names, function names, env keys,
  test counts) against the live tree.
- Reproduced gates: `ruff check`, `mypy src`, `pytest` (unit + integration vs
  `scout_test`), `constitution_check.py`.

## Findings — FIXED this audit

### F-001 (high) — `api/decisions.py` was broken and mypy-silent
The file (timestamped today, mid-edit during an interrupted session) imported a
**non-existent module** `scout.features.decisions.infrastructure
.SqlAlchemyDecisionRepository` (no `features/decisions` exists; the real repo is
`SQLDecisionRepository` in `infrastructure/db/repositories.py`), called a
**module-level `create_decision`** that does not exist (`DecisionService
.create()` is the real API), used **undefined `HTTPException`** (only
`APIRouter/status/JSONResponse` imported), and mapped response fields from
`decision.verdict/score/...` while those live on `decision.result.*`.
The router was imported in `api/main.py` but never included — so mypy (which
analyzes the module) should have caught it; the file was corrupted after the
last green gate.
- **Fix**: rewrote `api/decisions.py` against real `PipelineRoot` →
  `DecisionService` (via new `RootDep` in `api/deps.py`), correct 404 mapping,
  `DecisionOptions` construction, `_to_response()` reading `decision.result.*`.
  Router stays **unwired** until FAZ 014 authorization exists (documented in
  the module docstring).
- Also removed the dangling `decisions_router` import from `api/main.py`.

### F-002 (medium) — `docs/CONFIGURATION.md` missing 5 env rows
`SC_JWT_ISSUER`, `SC_JWT_AUDIENCE`, `SC_JWT_KEY_ID` (FAZ 013) and
`SC_OTEL_SERVICE_NAME`, `SC_OTEL_SAMPLE_RATIO` (FAZ 010) were implemented in
`Settings` + `.env.example` but absent from the reference doc. Constitution R7
only enforces `.env.example`↔`Settings`; the doc drifted.
- **Fix**: added the 5 rows.

### F-003 (medium) — `ARCHITECTURE.md` stale dual-layout text
The "Actual state (FAZ 001)" section still described `src/scout` and
`backend/src/scout` as parallel trees with "**Reconciliation target of
FAZ 002 (RISK-001)**" — RISK-001 was resolved at FAZ 002 and the layout is
single-root since.
- **Fix**: rewrote the section to the current single-root layout +
  auth (FAZ 013) + "decision routes not yet wired" status.

### F-004 (medium) — `README.md` broken/incorrect quickstart
- `cd backend && alembic upgrade head` — no Alembic until FAZ 016 → schema is
  created by tests/seed today.
- Integration tests env var named `SC_DATABASE_URL`; the real var is
  `SC_TEST_DATABASE_URL`.
- `features/` list mentioned only tenants.
- **Fix**: corrected all three.

### F-005 (medium) — `Makefile` targets pointed at not-yet-existing machinery
- `migrate`/`make-migration` ran `alembic` with no `alembic.ini`/`alembic/`
  (FAZ 016) → cryptic failure.
- `worker` ran `scout.workers.celery_app` — module does not exist (jobs land
  FAZ 021+).
- **Fix**: guarded targets now print an explicit FAZ owner and exit 0.

## Verified-clean (no finding)
- **Constitution ↔ checker agreement**: R1–R7 as documented match the AST checker
  (layering map, timestamp/provenance R2 incl. the 4-table allowlist, R3/R4,
  R6 ADR discipline, R7 env sync). `0 fail(s), 0 warn(s)`.
- **ADR discipline**: 001–008 + 012 unique/sequential; ADR-008 correctly marked
  "superseded by ADR-012" in the index only; headings + Status/Context/
  Decision/Consequences present; README index current.
- **No TODO/FIXME/XXX or bare `print()` anywhere in `src`**; no stale seam
  symbols (`build_engine`/`session_scope`/`sync_database_url`/`domain.players`)
  anywhere except the intentional negative assertion in `test_config.py`.
- **Risk register ↔ reports ↔ threat model**: RISK-002 closed by ADR-012;
  RISK-014 closed; RISK-016 partially mitigated at FAZ 013 (hashing + JWT
  hardening; curve/rotation/limiter → FAZ 020); threat-model `[existing]` rows
  match real controls (JWT forgery, admin-cred hashing).
- **Env drift**: `.env.example` ↔ `Settings` in sync (R7 machine-checked;
  `test_env_example_sync` green).
- **Live seed**: `seed.main()` runs end-to-end against real PostgreSQL
  (flush-grouped inserts, FK-ordering fix from FAZ 013) — first working live
  seed in project history.

## Outstanding (tracked, owned by future phases)
| ID | Finding | Severity | Owner | Note |
|----|---------|----------|-------|------|
| O-001 | `StarletteDeprecationWarning` (httpx/`httpx2` testclient) | L | upstream | fastapi.testclient import deprecation; revisit when starlette drops httpx |
| O-002 | GitHub Action pins (checkout@v7, setup-uv SHA) not live-verified | L | FAZ 007 | actionlint clean locally; verify at first GitHub push |
| O-003 | `SessionFactory._context` vestigial | L | FAZ 021 | pre-existing (SR-012-05); cleanup with worker infra |
| O-004 | CI `make test` runs without `SC_TEST_DATABASE_URL` → integration skip in CI | decision | CI | by design; a dedicated integration job could set it later |
| O-005 | `decisions` routes unwired (exist, correct, no exposure) | M | FAZ 014 | wire behind `authorize_token` + tenant + `require_role` |

## Environment notes (not repo findings)
- Docker Desktop daemon was down mid-audit (Postgres unreachable) → restarted;
  integration suite re-passed.
- A transient App-Control (`os error 4551`) blocked `mypy` spawn once;
  `uv run python -m mypy` succeeded and gates are green.

## Exit state
ruff clean · mypy clean (44 files) · 108 tests passed (incl. 3 integration) ·
constitution `0 fail(s), 0 warn(s)`.