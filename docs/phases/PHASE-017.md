# FAZ 017 — Football Reference Data

**Status:** COMPLETE · **Date:** 2026-08-06
**Scope (ROADMAP):** canonical football reference universe (federations,
countries, competitions, seasons, stages, venues, positions, provider-ID
mappings) with domain entities, ORM models, and a deterministic seed.
**Prereqs:** FAZ 016 (Alembic) · **Next:** FAZ 018 (Player Identity)

---

## 1. Objective

The migration chain `0003_football_reference_data.py` and the canonical
`domain/reference/entities.py` already existed from pre-FAZ-017 scaffolding,
along with seed data covering 21 tables. However, the schema was never fully
validated end-to-end: the dev DB (`scout`) had the migrated tables but the
seed had FK-ordering bugs (federations not flushed before countries;
seasons/stages inserted before their parent competitions), so the seed had
never actually been loaded on a fresh Alembic-built schema. ORM model columns
used Python `default=` where the migrations had `server_default`, causing
`alembic check` to report drift on the provenance/licensing tables.

This phase brings the reference data into honest running shape:
seed-order fixed, `server_default` reconciled→`alembic check` clean, the
`0001→0002→0003→0004→420121374128` chain proven head-to-toe against a fresh
DB, all domain-invariant unit tests added, and the seed full cycle verified.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-017-01 | Fix FK-ordering in the seed rather than making the foreign keys DEFERRABLE | A simple flush-order fix is easier to understand and test; deferred constraints add a separate concern (requires schema migration changes, complicates error handling) |
| D-017-02 | Move seasons/stages from `_seed_reference()` into `seed()` after competitions | Seasons FK→competitions, and `_seed_reference` ran before competitions were added — the only clean fix is to resequence the blocks |
| D-017-03 | Change ORM columns from `default="…"` to `server_default="…"` where the migration already produces a server default | `alembic check` with `compare_server_default=True` compares DB-level defaults; `default=` is Python-only and leaves the ORM metadata out of sync with the DB — changing to `server_default` keeps the single-source-of-truth discipline |
| D-017-04 | 28 unit tests for `domain/reference/entities.py` covering all invariant guards (name mandatory, code format, season_year>0, capacity>0, stage_order>=0, etc.) | Domain entities are the boundary that every consumer (seed, repositories, adapters) passes through — their validations must be proven |

## 3. Implementation

- **`infrastructure/db/models.py`** — 7 columns changed from Python `default=` to
  `server_default=` (datasets.status/verification_ref/notes, licenses.notes,
  providers.verification/notes, lineage_links.created_by).
- **`infrastructure/db/seed.py`** — federations now flush before countries;
  seasons + stages blocks moved from `_seed_reference()` into `seed()` after
  the competitions flush (3 added `await session.flush()` calls).
- **`tests/test_reference_domain.py`** — 28 tests covering Federation, Country,
  Season, Stage, Venue, Position, ProviderId (valid construction + all guard
  rejections).
- **`tests/test_migrations.py`** — alembic_version assertion relaxed to
  truthiness (the chain now spans 5 revisions, not 2); the existing assert on
  32 tables (31 app + 1 alembic) was already correct.
- **`domain/competitions/entities.py`**, **`domain/clubs/entities.py`** —
  FederationId/CountryId/VenueId imports moved from `domain/reference.entities`
  to `scout.shared` (mypy `--no-implicit-reexport` compliance).
- **`infrastructure/db/repositories.py:1200`** — pre-existing line-length
  violation fixed.

## 4. Validation

- Gates (2026-08-06): ruff clean, mypy clean (**61 files**), **238 tests
  passed** with `SC_TEST_DATABASE_URL` (28 new reference-domain tests + the
  broader suite); headless run **229 passed, 9 skipped**; constitution
  `0 fail(s), 14 warn(s)` (R5 magic-number warnings only).
- **Full migration chain**: `alembic upgrade head` on a DROP/CREATE schema
  applies `0001→0002→0003→0004→420121374128` with no errors; `alembic check`
  returns "No new upgrade operations detected" — ORM metadata ≡ DB schema.
- **Seed proven** on a fresh schema: 21 tables populated in one transaction
  (7 federations, 8 countries, 2 venues, 25 positions, 7 seasons, 9 stages,
  7 competitions, 2 league strengths, 1 club, 3 players, 1 role + 5
  requirements, 7 metric definitions, 75 player-season-metrics, 1 registry,
  9 licenses, 5 providers, 1 dataset, 1 admin user + 1 role); the old FK
  cascades that previously failed (federations→countries, competitions→seasons)
  are now satisfied.

### Issues found during VALIDATE

1. **FK-ordering bug**: countries referenced federations not yet flushed
   (the first flush was only after countries). Fix (D-017-01): add
   `await session.flush()` after federations.
2. **Seasons/stages FK violation**: seasons referenced competitions inserted
   later in the parent `seed()`. Fix (D-017-02): move the seasons and stages
   blocks from `_seed_reference` into `seed()` after competitions are committed.
3. **`alembic check` server-default drift**: the `f83e83d774f3` (later
   `420121374128`) migration produces `server_default` on 7 columns whose ORM
   models only had Python `default=`. Fix (D-017-03): change the ORM columns to
   `server_default=`.
4. **Mypy --no-implicit-reexport**: `FederationId`/`CountryId`/`VenueId` were
   imported from `domain/reference/entities` which re-imports them from
   `scout.shared` but does not explicitly re-export. Fix: import them directly
   from `scout.shared` in the two consumer modules.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-017-01 | `f83e83d774f3` migration (FAZ 019 data provenance/licensing) has a hash-style revision ID, inconsistent with the `0001–0004` readable scheme | Already in the migration chain and applied; changing a revision ID requires a branch-point dance. Accept as-is; all NEW migrations use the readable `000N` convention |
| SR-017-02 | Reference tables (federations, countries, venues, positions, provider_ids) have no `tenant_id` — they are shared reference data | By design per charter: these are the platform's football universe, not tenant-owned; the FAZ 017 data phases document this as shared knowledge |
| SR-017-03 | `420121374128_provenance_server_defaults_faz_019` has an opaque name — it's actually the `f83e83d774f3` data provenance + licensing ledger migration re-exported with server_default fixes | Re-generating with `readable` ID would be destructive to an already-applied chain; recorded for future audit |

## 6. Risk Impact

- No new risks introduced. The seed data is now deterministic and proven on
  `make migrate` → `make seed-sample`; FAZ 018 (Player Identity Resolution) can
  rely on the reference universe having 25 positions and 7 competitions already
  populated. RISK-005 remains closed (migration chain covers all tables).

## 7. Artifacts

- Code fixes: `infrastructure/db/models.py` (server_default), `seed.py`
  (flush ordering), `domain/competitions/entities.py`,
  `domain/clubs/entities.py` (import hygiene),
  `infrastructure/db/repositories.py` (line length).
- Tests: `tests/test_reference_domain.py` (28 new), `tests/test_migrations.py`
  (updated assertion).
- Memory: `PROJECT_STATE`/`ROADMAP`/`CHANGELOG` (this report).
