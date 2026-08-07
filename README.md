# Scout — Football Recruitment Intelligence Platform

> **Should Club X sign Player Y for Role Z?**

AI-powered football recruitment operating system. Not a SofaScore / Transfermarkt /
Wyscout / FBref clone — a decision engine whose every output is explainable,
versioned, and reproducible.

## Principles

- Everything contextual — no naked averages. Every metric carries opponent
  quality, league strength, role, game state, minute reliability, confidence,
  evidence, feature importance, and data quality.
- Every prediction ships confidence + confidence interval + evidence +
  feature importance + training/model version + data quality. Never hide uncertainty.
- LLMs only explain verified outputs. They never compute metrics.
- Clean Architecture, DDD, repository pattern, DI, service layer. Module
  organization follows ADR-023: generic subdomains (auth, audit, tenancy) are
  vertical slices under `features/`; the football core domain stays layered
  across `domain/` + `application/` + `infrastructure/`.
- Scale story: 10M players, 500 competitions, 1000 clubs, 50 years of data.
- UEFA-audit-able: golden regression records + registry replay.

## Docs (read before code)

1. `docs/01-architecture.md` — layers, module map, decision pipeline
2. `docs/02-database.md` — storage split, tables, indexes, versioning
3. `docs/03-api.md` — REST v1 contracts, decision record contract
4. `docs/04-ml-interfaces.md` — hybrid rules + calibrated model + LLM explainer
5. `docs/05-testing.md` — quadrant strategy + golden records
6. `docs/06-tradeoffs.md` — why every decision was made

## Layout

```
backend/
  src/scout/
    api/            FastAPI delivery, RBAC, OpenAPI
    application/    use-cases + ports + decision pipeline
    domain/         pure business logic (zero I/O)
    infrastructure/ SQLAlchemy, repositories, model registry, LLM adapter
  features/       bounded-context features (tenants, auth, audit)
    common/         config, db, errors, ids, logging, tenant
    shared/         typed ids, provenance, value objects
docs/               design contracts, charter, phase reports
  tests/
    unit/           no database required — `make test-unit`, ~1s
    integration/    real PostgreSQL via SC_TEST_DATABASE_URL
Makefile            dev task runner (uv)
```

Golden-record regression (REQ-TEST-001) and performance suites are planned
for FAZ 030/078; they do not exist yet and are deliberately not listed above.

## Quickstart

```bash
uv sync --directory backend --extra dev --frozen
cp .env.example .env          # configure SC_DATABASE_URL
docker compose up -d --wait
uv run --directory backend alembic upgrade head
uv run --directory backend python -m scout.infrastructure.db.seed
uv run --directory backend uvicorn scout.api.main:app --reload
uv run --directory backend pytest
```

The `make` targets remain available on Unix/CI hosts. On Windows, use the uv
commands above because GNU make is not part of the project prerequisites.

Migrations live in `backend/migrations/` (Alembic, async; current head `0014`,
verified 2026-08-07 via `alembic heads`/`alembic history` — see
`docs/audits/PHASE-020-1-FINAL-GATE.md`). During development:
`make migrate` applies pending revisions; `make make-migration name="..."`
generates an autogenerate revision (always review it); `make migration-check`
runs `alembic check` (drift between models and schema).

Integration tests (`pytest -m integration`) require `SC_TEST_DATABASE_URL`
pointing at a dedicated PostgreSQL database (e.g. `scout_test`). See
`docker-compose.yml`. The integration suite runs the real migration chain
against that database and asserts it matches the models with zero drift.
