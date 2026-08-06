# PHASE-020 Claude Remediation Report

**Date:** 2026-08-06

Scope of this session's code changes: close the highest-value remaining gaps identified during independent re-verification of GPT-5.6's audit, using the smallest correct fix in each case, without implementing Phase 21+ feature work. Nothing in this report was fabricated — every command and its output in `PHASE-020-CLAUDE-VALIDATION-REPORT.md` was actually run against the live `scout_test` PostgreSQL database (part of the already-running `docker compose` dev stack).

## Files Changed

### `backend/migrations/versions/0009_raw_manifest_worm.py` (new)
Adds `BEFORE UPDATE/DELETE/TRUNCATE` triggers on `raw_manifests`, identical in structure to the existing `audit_events` WORM triggers (`0002_audit_events_worm.py`). Closes: raw-manifest immutability was previously enforced only by an application-layer guard in `save_raw_manifest()` plus a `CHECK (immutable IS TRUE)` constraint on one column — nothing stopped a direct `UPDATE raw_manifests SET content_sha256 = ...`. Same table-owner bypass caveat as `audit_events` applies and is documented on the table comment (RISK-018/RISK-024).

### `backend/migrations/versions/0010_player_search_index.py` (new)
Adds `pg_trgm` GIN indexes on `players.full_name` and `players.nationality`, matching declarations added to `PlayerRow.__table_args__` in `models.py` (needed so `alembic check` sees no drift). Closes: `SQLPlayerRepository.list()`'s `ILIKE '%q%'` search had no supporting index, forcing a sequential scan on every player search request.

### `backend/src/scout/infrastructure/db/models.py`
- Added the two trigram `Index(...)` declarations to `PlayerRow.__table_args__`.
- Added a `comment=` to `RawManifestRow.__table_args__` matching the new migration's `COMMENT ON TABLE`, so `alembic check` (which compares ORM metadata to the live schema) does not flag the new comment as drift.

### `backend/src/scout/infrastructure/db/repositories.py`
- `SQLRoleRepository`: split `_hydrate` into `get()` (single-role query, unchanged shape) and `list()`, which now batch-loads every role's requirements in **one** `role_id.in_(...)` query instead of one query per role (was N+1).
- `SQLDecisionRepository.list()`: now batch-loads evidence for the whole result page in **one** `decision_id.in_(...)` query instead of one query per decision (was N+1). Extracted the shared row→`EvidenceItem` mapping into a module-level `_to_evidence_item()` helper, reused by both `list()` and the existing single-decision `_load_evidence()`.
- Added `from collections import defaultdict` and `from collections.abc import Sequence` imports required by the above.

### `backend/tests/conftest.py`
`reset_schema()`'s blanket `TRUNCATE` now also disables/re-enables the new `raw_manifests` WORM trigger around the truncate, mirroring the existing `audit_events` handling — required because the new migration 0009 trigger otherwise blocks the test fixture's own cleanup `TRUNCATE`.

### `backend/tests/test_tenant_membership_http.py` (new)
A real, unfaked end-to-end regression test proving the C-001 fix through the actual HTTP path: unlike every existing HTTP test (`test_authz_http.py` and siblings), this does **not** override `get_tenant_context` or `authorize_token` — both run for real against a real PostgreSQL database. Only `get_session`/`get_root` are overridden, purely to point at the isolated `scout_test` database rather than whatever runtime another test's `lifespan` may already have configured process-wide. Three tests: a member-tenant request succeeds (200), a non-member-tenant request with the *same* JWT is rejected (403) — this is the literal scenario GPT-5.6 reproduced as a live bypass — and an unauthenticated request is rejected (401).

Building this test required solving a real engineering problem, documented in the test's own docstring: `TestClient` drives the ASGI app on its own event loop, distinct from pytest-asyncio's; constructing the async SQLAlchemy engine in the wrong loop crashes asyncpg with "attached to a different loop." The fix follows the same pattern the codebase's own `lifespan`/`configure_runtime` already uses — the engine is constructed lazily, on first use, from inside the dependency override itself (i.e., inside whichever loop `TestClient` is actually running on), while one-time setup (schema reset + seeding two tenants, one user, one membership) runs in its own fully self-contained `asyncio.run()` call, disposed before `TestClient` starts.

### `RISK_REGISTER.md`
Added RISK-023 (query patterns — partially mitigated), RISK-024 (raw-manifest DB immutability — closed), RISK-025 (`provider_ids` missing FK — open), RISK-026 (financial context not used in scoring — open), RISK-027 (`verify_chain` reorder claim — assessed, not a defect, documented so it isn't re-litigated without new evidence).

### `docs/02-database.md`
Migration table patched to include `0008_decision_idempotency` (which existed but was undocumented — a gap an earlier verification pass flagged) plus the two new migrations `0009`/`0010` from this session.

### `docs/audits/PHASE-020-CLAUDE-AUDIT.md`, `PHASE-020-CLAUDE-REMEDIATION-BACKLOG.md` (new)
The independent audit and updated backlog documents (see those files).

## Addendum: WORM Owner-Bypass Closed (after explicit user request)

The user asked, after reviewing the initial report, for the deferred audit-WORM owner-bypass fix (H-005/RISK-018/P0-09) to be implemented rather than left open. It was, incrementally, with validation at each step:

### `backend/migrations/versions/0011_app_role_separation.py` (new)
Creates `scout_app`, a non-superuser Postgres role granted ordinary DML (SELECT/INSERT/UPDATE/DELETE) on every current table except `audit_events` and `raw_manifests`, which get SELECT/INSERT only — matching actual required app access, not just a workaround. `scout_app` owns nothing, so it cannot `ALTER`/`DISABLE TRIGGER`. `ALTER DEFAULT PRIVILEGES` covers tables created by future migrations; any future WORM-style table must add its own explicit restriction, same as this one does (a documented discipline gap, not a silent one).

### `backend/src/scout/common/config.py`
Added `Settings.migration_database_url` (`SC_MIGRATION_DATABASE_URL`) and a `resolved_migration_database_url()` helper — Alembic always connects as the owning role, independent of what the app's `SC_DATABASE_URL` points at.

### `backend/migrations/env.py`
Now calls `settings.resolved_migration_database_url()` instead of `settings.database_url` directly.

### `.env.example`
`SC_DATABASE_URL` now defaults to `scout_app` credentials (the intended end-state for the app); `SC_MIGRATION_DATABASE_URL` added, defaulting to the owner (`scout`).

### `backend/tests/conftest.py`
`reset_schema()` rewritten to perform all privileged operations (initial `DROP SCHEMA`/`CREATE SCHEMA`, and the per-test WORM-trigger-toggle-and-truncate cycle) through a dedicated owner-role connection built from `SC_MIGRATION_DATABASE_URL`, independent of whatever role the caller's own `session` argument uses. This is what makes it possible for DB-gated tests to run with the app connecting as `scout_app` at all.

### `backend/tests/test_app_role_privilege_separation.py` (new)
Four tests, connecting directly as `scout_app` via raw `asyncpg` (a database-privilege boundary test, not an application-behavior test): (1) `scout_app` can still insert audit events — the fix doesn't just lock everything down; (2) `scout_app` cannot `UPDATE audit_events` at all — denied by GRANT, before the trigger is even reached; (3) `scout_app` cannot `ALTER TABLE audit_events DISABLE TRIGGER USER` — the exact command that previously succeeded as the owning role; (4) `scout_app` retains full DML on ordinary tables. All 4 pass.

### `backend/tests/test_migrations.py`, `backend/tests/test_audit_repository.py`
Running the full suite with `SC_TEST_DATABASE_URL` pointed at `scout_app` initially produced 250/252 passing — the 2 failures were these two files, which directly build their own owner-privileged connections from `SC_TEST_DATABASE_URL` for legitimate reasons (rebuilding the whole schema from scratch; simulating a privileged DBA-level tamper to prove `verify_chain` detects it) but assumed that URL was always the owner. Both were fixed to derive their owner connection from `SC_MIGRATION_DATABASE_URL` instead (falling back to `SC_TEST_DATABASE_URL` when unset, preserving old behavior). Re-run: 252/252.

### `.github/workflows/quality-gates.yml`
CI now runs the app/test suite as `scout_app` by default (`SC_DATABASE_URL`/`SC_TEST_DATABASE_URL`), with `SC_MIGRATION_DATABASE_URL` for the owner. Also added an explicit `make migrate && make migration-check` step, which didn't exist before (closing part of H-008's "no drift gate in CI" gap as a direct side effect of needing migration 0011 to run before tests). Simulated locally with the same env vars (no `make` on this Windows host, so the underlying `alembic upgrade head`/`alembic check` commands were run directly) — clean.

### Validation sequence (all real, all passing)
1. Direct `psql` as `scout_app`: disable-trigger attempt → `permission denied for table audit_events`.
2. Direct `psql` as `scout_app`: `UPDATE audit_events` → `permission denied`.
3. `pytest tests/test_app_role_privilege_separation.py` → 4/4 passed.
4. Full suite with `SC_TEST_DATABASE_URL=scout_app` → 250/252 (2 pre-existing owner-assumption bugs found and fixed) → 252/252.
5. Full suite with the split unset (old single-role mode) → 252/252 (backward compatible).
6. `ruff`/`mypy`/`constitution`/`alembic check` → all clean in both modes.

RISK-018 updated from "partially mitigated" to "mitigated" in `RISK_REGISTER.md`. The one piece of RISK-018 not addressed by this fix — an independent, durable chain-head signature anchored outside PostgreSQL — is a different mechanism (cryptographic anchoring, not role permissions) and remains explicitly open.

## What Was Deliberately Not Fixed, and Why

See "Deliberately Not Attempted This Session" in `PHASE-020-CLAUDE-REMEDIATION-BACKLOG.md` for the full reasoning on what's still open. The audit WORM table-owner bypass (H-005), originally deferred here for the same reason, was subsequently implemented and validated after the user explicitly requested it — see the Addendum above. Duplicate `NotFoundError`/pagination classes remain left alone — mechanical but broad, better done with full regression coverage in a dedicated pass. Anything that would constitute new Phase 21+ feature work (a provider adapter, the canonical event/appearance grain, financial-context-aware scoring, the expanded football reference model) was correctly left alone per the explicit instruction not to implement future-phase features during this remediation.

## Regression Tests Added

- `tests/test_tenant_membership_http.py` — 3 tests proving the C-001 tenant-isolation fix through the real, unfaked HTTP path.
- `tests/test_app_role_privilege_separation.py` — 4 tests proving the H-005/RISK-018 WORM owner-bypass fix, connecting directly as the new least-privilege `scout_app` role.
- `tests/test_migrations.py`, `tests/test_audit_repository.py` — updated (not new) to use the owner-role connection explicitly for their legitimately-privileged operations, rather than assuming `SC_TEST_DATABASE_URL` is always the owner.
- The N+1 query-batching changes and the four new migrations (`0009`-`0011`) are exercised by the existing test suite, since they change query plans/schema/privileges, not observable behavior.

## Net Test Count

245 passed (baseline, personally re-verified before any changes) → 252 passed (245 + 3 tenant-membership + 4 app-role tests) after this session's changes, 0 skipped, 0 failed, against real PostgreSQL — verified in **both** the default single-role mode and with the app running as the new least-privilege `scout_app` role.
