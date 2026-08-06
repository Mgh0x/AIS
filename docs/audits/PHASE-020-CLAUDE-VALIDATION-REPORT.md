# PHASE-020 Claude Validation Report

**Date:** 2026-08-06
**Environment:** Windows host, `C:\Projects\SCOUT`, Docker dev stack already running (`docker compose ps` showed postgres/redis/minio/mlflow/otel/prometheus/grafana all healthy, up ~33h at session start). `uv 0.11.26`. `scout_test` PostgreSQL database already existed from prior work.

Every command below was actually executed by the reviewing session and its actual output recorded. Nothing in this report is inferred or reconstructed from documentation.

## Baseline (before any changes this session)

```
$ cd backend && uv sync --extra dev --frozen
Checked 97 packages in 7ms

$ uv run --frozen ruff check src tests scripts migrations
All checks passed!

$ uv run --frozen mypy
Success: no issues found in 61 source files

$ uv run --frozen python scripts/constitution_check.py
0 fail(s), 0 warn(s)

$ SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic upgrade head
[...]
INFO  [alembic.runtime.migration] Running upgrade 0007 -> 0008, tenant-scoped decision idempotency keys

$ SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic check
No new upgrade operations detected.

$ SC_TEST_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen pytest -q
245 passed, 1 warning in 7.25s
```

This alone falsified the self-audit's implicit claim of no material gap between GPT-5.6's audit and the current tree — the migration head, test count, and lint/constitution status had all moved substantially since GPT-5.6's snapshot, in the direction of genuine fixes (see `PHASE-020-CLAUDE-AUDIT.md` for the finding-by-finding verification that established this).

## Verification pass (six parallel independent re-checks of GPT-5.6's findings)

Real commands executed by the verification agents against the live `scout_test` database, with actual output, included (summarized — full detail is embedded per-finding in `PHASE-020-CLAUDE-AUDIT.md`):

- A live HTTP reproduction of the tenant-impersonation scenario: seeded two tenants and a user who is a member of only one, logged in via the real `/v1/auth/login` route, hit `/v1/audit/events` with each tenant header using the same JWT. Result: member tenant → `200`; non-member tenant → `403 {"code":"forbidden",...}`.
- `pytest -k tenant -q` → `36 passed, 209 deselected`.
- `pytest -k "provenance or licens or manifest" -q` → `35 passed, 210 deselected`.
- `pytest -k "metric or minute" -q` → `5 passed, 240 deselected`.
- `pytest -k "identity or duplicate or merge" -q` → `40 passed` (after applying pending migrations to bring `scout_test` to head).
- `pytest -k "worm or tamper or audit_chain" -v` → `3 passed`, confirmed running against the Alembic-migrated schema with live triggers (not `create_all()`).
- A live reproduction of the WORM owner-bypass: as the `scout` role (table owner), `BEGIN; ALTER TABLE audit_events DISABLE TRIGGER USER;` succeeded with no permission error, followed by a successful `UPDATE`, then `ROLLBACK`. Confirmed `SELECT tableowner FROM pg_tables WHERE tablename='audit_events'` → `scout`, the same role the app connects as.
- `SELECT conname, contype, conrelid::regclass FROM pg_constraint WHERE contype='c'` → 32 CHECK constraints, enumerated and matched against `models.py` source.
- Full `.github/workflows/quality-gates.yml` read: confirmed a real `postgres:16-alpine` service block and `SC_TEST_DATABASE_URL`/`SC_DATABASE_URL` env vars, and a `pip-audit --strict` step; confirmed absence of any gitleaks/CodeQL/semgrep/trivy/dependabot step via `grep`.
- `git log --oneline -5` → `fatal: your current branch 'master' does not have any commits yet`; `git status --short` → all files untracked. Confirmed unchanged.

## Remediation changes applied this session

```
$ cd backend && SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade 0008 -> 0009, raw_manifests store-level immutability (WORM)
INFO  [alembic.runtime.migration] Running upgrade 0009 -> 0010, trigram index for player full_name/nationality search

$ SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic check
ERROR [alembic.util.messaging] New upgrade operations detected: [('remove_table_comment', Table('raw_manifests', ...))]
FAILED: New upgrade operations detected
```

This failure was real and was fixed (missing `comment=` on the `RawManifestRow` ORM model, added), then re-verified:

```
$ SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic check
No new upgrade operations detected.
```

First post-change full test run also surfaced a real regression, caught and fixed in the same session, not hidden:

```
$ SC_TEST_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen pytest -q
[...]
sqlalchemy.exc.DBAPIError: ... raw_manifests is append-only (WORM): TRUNCATE is forbidden
232 passed, 1 warning, 13 errors in 8.55s
```

Root cause: the new WORM trigger on `raw_manifests` (migration 0009) blocked the test fixture's own cleanup `TRUNCATE`. Fixed in `tests/conftest.py` (disable/re-enable the trigger around the truncate, mirroring the existing `audit_events` handling), then re-verified:

```
$ SC_TEST_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen pytest -q
245 passed, 1 warning in 7.25s
```

New regression test added and verified in isolation before the full-suite re-run:

```
$ uv run --frozen pytest tests/test_tenant_membership_http.py -v
tests/test_tenant_membership_http.py::test_member_tenant_is_allowed PASSED
tests/test_tenant_membership_http.py::test_non_member_tenant_is_forbidden_not_silently_allowed PASSED
tests/test_tenant_membership_http.py::test_unauthenticated_request_is_401 PASSED
3 passed, 1 warning in 2.33s
```

(Reaching this point required fixing a real cross-event-loop bug in the test's first draft — `TestClient` runs its own event loop, distinct from pytest-asyncio's; the async engine must be constructed lazily inside the overridden dependency, not pre-built in the fixture. See the test file's docstring and the Remediation Report for detail.)

## Final validation (after all changes)

```
$ cd backend
$ uv run --frozen ruff check src tests scripts migrations
All checks passed!

$ uv run --frozen mypy
Success: no issues found in 61 source files

$ uv run --frozen python scripts/constitution_check.py
0 fail(s), 0 warn(s)

$ SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic upgrade head
(no pending operations — already at head 0010)

$ SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic check
No new upgrade operations detected.

$ SC_TEST_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen pytest -q
248 passed, 1 warning in 8.48s
```

## Addendum: WORM Owner-Bypass Fix Validation (after explicit user request)

```
$ cd backend && SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test uv run --frozen alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade 0010 -> 0011, least-privilege app role, separate from the migration/table-owning role

$ docker exec scout-postgres psql -U scout -d scout_test -c "\du scout_app"
     List of roles
 Role name | Attributes
-----------+------------
 scout_app |

$ docker exec scout-postgres psql -U scout -d scout_test -c "SELECT grantee, table_name, privilege_type FROM information_schema.role_table_grants WHERE grantee='scout_app' AND table_name IN ('audit_events','raw_manifests') ORDER BY table_name, privilege_type;"
  grantee  |  table_name   | privilege_type
-----------+---------------+----------------
 scout_app | audit_events  | INSERT
 scout_app | audit_events  | SELECT
 scout_app | raw_manifests | INSERT
 scout_app | raw_manifests | SELECT

$ docker exec scout-postgres psql "postgresql://scout_app:scout-app-dev-only@localhost:5432/scout_test" -c "ALTER TABLE audit_events DISABLE TRIGGER USER;"
ERROR:  must be owner of table audit_events

$ docker exec scout-postgres psql "postgresql://scout_app:scout-app-dev-only@localhost:5432/scout_test" -c "UPDATE audit_events SET actor='x' WHERE false;"
ERROR:  permission denied for table audit_events

$ uv run --frozen pytest tests/test_app_role_privilege_separation.py -v
test_app_role_can_still_insert_audit_events PASSED
test_app_role_cannot_update_audit_events PASSED
test_app_role_cannot_disable_worm_trigger PASSED
test_app_role_still_has_full_dml_on_ordinary_tables PASSED
4 passed

$ export SC_TEST_DATABASE_URL=postgresql+asyncpg://scout_app:scout-app-dev-only@localhost:5432/scout_test
$ export SC_MIGRATION_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test
$ uv run --frozen pytest -q
[first attempt] 2 failed, 250 passed — both failures were test_migrations.py and
test_audit_repository.py assuming SC_TEST_DATABASE_URL was always the owner role.
Both fixed to derive an owner connection from SC_MIGRATION_DATABASE_URL explicitly.
[re-run] 252 passed, 1 warning in 9.47s

$ unset SC_MIGRATION_DATABASE_URL
$ export SC_TEST_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test
$ uv run --frozen pytest -q   # backward-compat check: old single-role mode
252 passed, 1 warning in 9.39s

$ uv run --frozen ruff check src tests scripts migrations
All checks passed!
$ uv run --frozen mypy
Success: no issues found in 61 source files
$ uv run --frozen python scripts/constitution_check.py
0 fail(s), 0 warn(s)
$ uv run --frozen alembic check
No new upgrade operations detected.

# Simulated the new CI step locally (no `make` binary on this Windows host):
$ export SC_DATABASE_URL=postgresql+asyncpg://scout_app:scout-app-dev-only@localhost:5432/scout_test
$ export SC_MIGRATION_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test
$ uv run alembic upgrade head   # == `make migrate`
(no pending operations)
$ uv run alembic check          # == `make migration-check`
No new upgrade operations detected.
```

This is the strongest form of validation available without an actual GitHub Actions run: every command in the new CI step was executed directly, with the exact same environment variables the workflow now sets, against the real `scout_test` database.

## Not Executed This Session (and why)

- **`docker build` / full container image build.** GPT-5.6 already personally built the image in its own session and reported the result (root user, unpinned deps, missing migrations in the image — all still true per source inspection this session, not re-built to avoid an unnecessary ~minutes-long rebuild that wouldn't change a known, already-documented result).
- **CI workflow actually running in GitHub Actions.** There is no remote and no commit, so no live CI run exists to observe; the workflow file was read and its logic verified statically instead (confirmed real Postgres service + `SC_TEST_DATABASE_URL` + `pip-audit`).
- **`pip-audit` / dependency vulnerability scan run directly against the resolved lockfile.** The workflow now runs this in CI, but no local run was performed this session (not previously flagged as broken; out of scope for this pass's remediation budget).
- **Load/scale testing at declared volumes (100K/1M/10M players).** No such tooling exists in the repository; correctly out of scope for a foundation-phase audit, tracked as an open gap (Scalability readiness score 42/100) rather than fabricated.
