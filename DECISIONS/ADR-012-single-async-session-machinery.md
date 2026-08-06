# ADR-012: Single async session machinery — tenancy folds into the async stack

- **Status**: accepted · **Date**: 2026-08-05 · **Decision makers**: engineering lead
- **Relates**: FAZ 012, RISK-002, ADR-008 (supersedes its coexistence clause), ADR-005, R2026-010
- **Supersedes**: the coexistence clause of ADR-008 ("either the sync seam is
  folded into the async stack or vice versa; no third session pattern") — the
  decision ADR-008 mandated at FAZ 012 is now made.

## Context
ADR-008 accepted two persistence paths until FAZ 012: the async engine stack
(`SessionFactory`, `AsyncSession`) used by the decision engine, and the sync
tenant feature (`scout.common.db` `build_engine`/`sessionmaker`,
`session_scope`). Two session patterns in one FastAPI app duplicate machinery,
risk event-loop blocking from sync calls, and split the ORM metadata across two
`Base` classes (naming convention on one, plain on the other) — a migration
hazard for FAZ 016 (Alembic needs a single `target_metadata`).

## Decision
We unify on the **async stack** as the single session machinery:

1. One `Base` (with the existing naming convention) lives in
   `scout.common.db` — the shared-kernel seat ADR-008 named as the natural home.
   `scout.infrastructure.db.session` re-exports it; every ORM model and the
   tenant layer register on that single metadata.
2. The tenant feature becomes fully async: `TenantRepository` port methods are
   `async`, `TenantUseCases` are `async`, and `SqlAlchemyTenantRepository`
   binds an `AsyncSession` from the shared `SessionFactory`.
3. The sync seam is removed from `scout.common.db` (`build_engine`,
   `build_session_factory`, `set_session_factory`, `session_scope`) and
   `Settings.sync_database_url()` is deleted. psycopg remains an installed
   driver (Alembic/scripts) but no web-framework path uses it.
4. Requests get one request-scoped `AsyncSession` via a FastAPI `yield`
   dependency; the tenant context is resolved from `SC_TENANT_HEADER`
   (`settings.tenant_header`) against the tenant repository (BC-1 boundary
   contract, `TenantContext`), 400 when the header is missing,
   404 when the tenant is unknown.

## Consequences
(+) One engine, one session factory, one metadata registry — Alembic (FAZ 016)
    gets a single `target_metadata`.
(+) No sync calls in the async web app; the tenant feature and decision engine
    share the same persistence idioms and can share future infrastructure.
(+) `TenantRequiredError`/`NotFoundError` flow unchanged; BC-1 stays a pure
    upstream (tenant context enters via header contract only — domain-map §7).
(-) The scaffold's sync repository was discarded and rewritten async (small
    codebase, no production callers yet — low cost).
(~) Celery workers (FAZ 091) may still need a sync path; that will be a
    deliberate worker-local decision, not a second web seam.
