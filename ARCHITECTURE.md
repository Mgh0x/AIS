# ARCHITECTURE

> Living architecture note. Canonical contracts: `docs/01-architecture.md`,
> `docs/02-database.md`, etc. Phase reports: `docs/phases/`. (index)

Living index; detailed contracts live in `docs/01-architecture.md` .. `docs/06-tradeoffs.md` (validated pre-FAZ-001) and later phases.

## Intended architecture (FAZ 001 view)
- **Style**: Clean/onion architecture, feature-first, DDD, repository pattern, DI.
  Dependency arrows point inward; `domain` is pure (no I/O).
- **Pipeline**: `POST /v1/decisions` → DecisionService → rules-check → calibrated
  model → combine (verdict/CI/confidence) → optional evidence-grounded LLM
  explainer → persist decision + evidence.
- **Storage**: PostgreSQL = curated features + decision OLTP. Raw tracking =
  object storage/Parquet + columnar (FAZ 023). Cache = Redis (FAZ 008/096).
- **Stack**: Python ≥3.12, FastAPI, SQLAlchemy 2 async, Alembic (FAZ 016),
  Pydantic settings (`SC_`), JWT/RBAC, pytest.

## Actual state (FAZ 020 remediation — see PROJECT_STATE.md)
- `backend/src/scout` — single canonical monorepo package root (FAZ 002, resolves
  RISK-001): `common` (config/errors/ids/tenant/logging), `shared`,
  `domain` (players/clubs/competitions/roles/metrics/decisions), `application`
  (ports + decision service/pipeline + ML ports), `infrastructure`
  (db async session + models + repositories + seed, ml, llm, observability),
  `features` (tenants, auth, audit), `api` (FastAPI: health, auth, decisions,
  audit and provenance; deps with authenticated tenant-membership and role gates).
- Status: async-only single-session machinery (ADR-012); Argon2id + JWT login,
  authenticated tenant memberships and server-side sessions live; purpose-aware
  provenance and raw manifests represented; **Alembic migration layer live
  through 0007** (`0001`-`0007` plus historical `420121374128`), URL from
  `SC_DATABASE_URL` via the single Settings contract, `make migrate` /
  `make make-migration` / `make migration-check`.
- `docs/01..06` — architecture/database/API/ML/testing/tradeoffs contracts.

## Guardrails (from constitution + charter)
- Every persisted row: created_at, updated_at, source, version.
- Every prediction: prediction, confidence, CI, evidence, feature importance,
  training version, model version, data quality.
- LLM = explainer only. No naked averages. Abstain on insufficient evidence.
