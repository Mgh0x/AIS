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

## Actual state (FAZ 021 — see PROJECT_STATE.md)
- `backend/src/scout` — single canonical monorepo package root (FAZ 002, resolves
  RISK-001): `common` (config/errors/ids/tenant/logging), `shared`,
  `domain` (players/clubs/competitions/roles/metrics/decisions/ingestion),
  `application`
  (ports + decision service/pipeline + ML ports + provenance + ingestion),
  `infrastructure`
  (db async session + models + repositories + seed, ml, llm, observability,
  ingestion/adapters + ingestion/storage),
  `features` (tenants, auth, audit), `api` (FastAPI: health, auth, decisions,
  audit and provenance; deps with authenticated tenant-membership and role gates).
- **Ingestion boundary (FAZ 021)**: a concrete `LocalArtifactAdapter` implements
  the frozen `ingestion_ports.ProviderAdapterPort` (keyword-only `resource_ref`);
  `IngestionService.ingest_resource` is the only sanctioned path to
  `register_raw_manifest` (it re-runs `assert_ingest_allowed`, recomputes and
  verifies SHA-256, lands bytes via a `RawArtifactStore` port, and records every
  attempt on a per-`(dataset_id, object_key)` run ledger whose states follow the
  pure-domain `IngestionState` machine). `dataset_capabilities` keeps zero vs
  unknown distinct (nullable `count`, pinned status/capability vocabularies).
  E2E-proven through the real licensing gate + WORM manifest with a real
  checksum (`tests/integration/test_ingestion_end_to_end.py`).
- Status: async-only single-session machinery (ADR-012); Argon2id + JWT login,
  authenticated tenant memberships and server-side sessions live; purpose-aware
  provenance and raw manifests, ingestion run ledger and capability register
  represented; **Alembic migration layer live
  through `0015`** (`0001`-`0015` plus historic `420121374128`), URL from
  `SC_DATABASE_URL`/`SC_MIGRATION_DATABASE_URL` via the single Settings
  contract, `make migrate` /
  `make make-migration` / `make migration-check`.
- `docs/01..06` — architecture/database/API/ML/testing/tradeoffs contracts.

## Guardrails (from constitution + charter)
- Every persisted row: created_at, updated_at, source, version.
- Every prediction: prediction, confidence, CI, evidence, feature importance,
  training version, model version, data quality.
- LLM = explainer only. No naked averages. Abstain on insufficient evidence.
