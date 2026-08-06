# SCOUT API Endpoints

> Auto-generated inventory. Last updated: 2026-08-06 (FAZ 019)

## Health (unauthenticated)

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET | `/health/live` | None | Liveness probe |
| GET | `/health/ready` | None | Readiness probe (DB, Redis, model) |

## Authentication

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `/v1/auth/login` | None | Email + password → JWT token |

## Decisions

| Method | Path | Auth | Role | Purpose |
|--------|------|------|------|---------|
| POST | `/v1/decisions` | Bearer | analyst+ | Create scouting decision |
| GET | `/v1/decisions/{id}` | Bearer | any | Read decision (tenant-scoped) |

## Audit

| Method | Path | Auth | Role | Purpose |
|--------|------|------|------|---------|
| GET | `/v1/audit/events` | Bearer | admin | List audit trail (paged, filtered) |

## Provenance (Data Licensing Ledger)

### Read (platform admin)

| Method | Path | Query Params | Purpose |
|--------|------|-------------|---------|
| GET | `/v1/provenance/licenses` | `limit`, `offset` | List licenses |
| GET | `/v1/provenance/providers` | `verification`, `limit`, `offset` | List providers |
| GET | `/v1/provenance/datasets` | `status`, `limit`, `offset` | List datasets |
| GET | `/v1/provenance/lineage` | `dataset_id`, `limit`, `offset` | List lineage links |
| GET | `/v1/provenance/datasets/{id}/compliance` | — | Compute live compliance profile |

### Write (platform admin only)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/v1/provenance/licenses` | Register a license |
| POST | `/v1/provenance/providers` | Register a provider |
| POST | `/v1/provenance/datasets` | Register a dataset |
| POST | `/v1/provenance/datasets/{id}/verify` | Verify a dataset |
| POST | `/v1/provenance/lineage` | Link an artifact to a dataset |

## OpenAPI

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET | `/docs` | None | Swagger UI |
| GET | `/openapi.json` | None | OpenAPI schema |

## Deprecated / Planned (not yet implemented)

Endpoints listed in `docs/03-api.md` for players, clubs, roles, competitions, models, and shortlists are **not yet implemented**. They will land in FAZ 031+ (Event Query APIs) and later.
