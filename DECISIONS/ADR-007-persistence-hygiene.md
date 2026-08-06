# ADR-007: Persistence hygiene — timestamps everywhere, provenance for data tables

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: constitution R2, ENGINEERING_CONSTITUTION B.7 · **Supersedes**: —

## Context
The constitution requires reproduction and audit ("raw data immutable,
derivations reproducible"). Without uniform timestamps and provenance,
replayed pipelines cannot be trusted field-by-field.

## Decision
Every ORM table has `created_at` + `updated_at` (shared `TimestampMixin` in
`scout.common.db`). Tables carrying external/derived football data also carry
`source` + `version` (`ProvenanceMixin`). System tables — `tenants`, `users`,
`user_roles`, `audit_events` — are the documented allowlist (timestamps only;
fake provenance would be dishonest). 15/15 tables conform.

## Consequences
(+) Every row is time-resolved and, for data rows, traceable to provider+version.
(+) One shared primitive; no per-file mixin drift.
(-) Inserts for data tables must always supply provenance (enforced NOT NULL).
(~) Schema audit at FAZ 016 (done 2026-08-06): conventions restated in Alembic
    house style — `backend/migrations/versions/0001_initial_schema.py`
    (UUID PKs, TimestampMixin/ProvenanceMixin, `audit_events` counted on the
    system-table allowlist, `updated_at` on the append-only row is inert —
    the `0002` WORM triggers make it unchangeable).