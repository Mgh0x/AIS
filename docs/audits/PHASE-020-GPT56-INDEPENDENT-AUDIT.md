# PHASE-020 GPT-5.6 Independent Audit

**Review date:** 2026-08-06

**Reviewer:** GPT-5.6 independent final reviewer

**Scope:** Phases 001-020, based on the repository state available in the shared workspace. The tree contains phase reports 001-019; no `PHASE-020.md` report exists.

**Decision:** **NO-GO - Phase 21 is blocked.**

## Executive Summary

The repository has a credible modular-monolith starting shape and several useful controls: a coherent recruitment decision mission, a single async SQLAlchemy metadata/session path, a working Alembic chain, Argon2id password hashing, pinned JWT verification, a tenant filter on decisions, a tamper-evident audit chain, and a licensing ledger that is at least honest about some unknown terms.

Those strengths do not make the foundation safe for ingestion and analytics. Two blockers are decisive:

1. Tenant context is selected from a caller-controlled `X-Tenant-Id` header and is never bound to the authenticated user. There is no user-to-tenant membership or tenant-scoped role relation. The same admin token was accepted for two different tenant contexts in the real application probe. This is a confirmed tenant-impersonation/BOLA design flaw.
2. The licensing gate is not purpose-aware. It can allow ingestion when commercial use, redistribution, AI training, or dataset-specific permitted use is unknown or prohibited, because those values are treated as restrictions rather than enforced decisions. `permitted_uses` is stored but never evaluated. This is unsafe before the first provider adapter ships.

Additional high-risk defects include model-registry bypass and nondeterministic model selection, cross-competition/version metric mixing, duplicated minute counts across metric/game-state rows, unsafe and incomplete identity merges, missing database range/enumeration constraints, owner-bypassable audit WORM triggers and a race-prone audit chain, stale JWT authorization, unprotected login throttling, incomplete raw-data lineage, CI that skips every database test, a failing full lint gate, no Git history or rollback snapshot, and substantial architecture/documentation drift.

The clean migration chain and full DB-gated test suite are real, but they prove only a limited part of the system. The current executable result is `238 passed` with PostgreSQL, while the required full lint command fails with 47 errors. CI does not provide PostgreSQL, so its published test job skips all DB-gated tests. No frontend exists. No provider adapter, raw immutable lake, canonical event schema, point-in-time feature contract, or model governance workflow exists yet.

## Review Boundary and Evidence Rules

- I reviewed the root documentation, phase reports 001-019, ADR index and files, architecture/database/API/ML/testing documents, threat/security/risk/data-governance documents, source, migrations, tests, Docker and CI configuration.
- I treated executable source and commands as authoritative over completion prose.
- The repository has no Git commits and no remote. The complete phase history was therefore unavailable; the review is of the current uncommitted tree.
- No Claude audit report was present in the shared workspace. `docs/audits/` contained only `FOUNDATION-AUDIT-001.md`; filename/content searches found no Claude report. Reconciliation is recorded in `PHASE-020-AUDIT-RECONCILIATION.md` without inventing Claude findings.
- No production source or configuration was modified by this review. Only the three requested audit documents are being added.

## What Was Actually Executed

### Environment

- Host: Windows, `C:\Projects\SCOUT`
- System Python: `3.14.4`
- Project Python selected by uv: `3.12.13`
- uv: `0.11.26`
- Docker Engine: `29.4.2` when the stack was started
- Git: repository initialized, branch `master`, no commits, no remote
- GNU `make`: unavailable on this host

### Commands and outcomes

| Command | Result personally observed |
|---|---|
| `git status --short --branch` | `## No commits yet on master`; all repository files are untracked |
| `git log --all --oneline --decorate -100` | No commits; the command reports the branch has no commits |
| `git remote -v` | No remote output |
| `docker compose config --quiet` | Passed with no output |
| `docker compose up -d --wait --wait-timeout 300` | Passed; PostgreSQL, Redis, MinIO, MLflow, OTel, Prometheus and Grafana became healthy/running |
| `cd backend; uv sync --extra dev --frozen` | Passed: `Checked 97 packages in 5ms` |
| `cd backend; uv run --frozen python --version` | `Python 3.12.13` |
| `cd backend; uv run --frozen python -c "import fastapi, pydantic, sqlalchemy, alembic"` | `core deps OK` |
| `cd backend; uv run --frozen python scripts/constitution_check.py` | Exit 0, `0 fail(s), 14 warn(s)`; all 14 were W5 magic-number warnings in identity code |
| `cd backend; uv run --frozen mypy` | Passed: `Success: no issues found in 61 source files` |
| `cd backend; uv run --frozen pytest -q` | `223 passed, 15 skipped, 1 warning in 1.00s`; all DB-gated tests skipped without `SC_TEST_DATABASE_URL` |
| `cd backend; uv run --frozen ruff check src tests scripts migrations` | Failed: `Found 47 errors`; failures include tracked migration files, `domain/clubs/entities.py`, and tests |
| `docker compose up -d --wait --wait-timeout 300` followed by `docker compose ps` | Stack state and health were observed successfully |
| `cd backend; uv run --frozen alembic history` | Five-revision chain observed: `0001 -> 0002 -> 0003 -> 0004 -> 420121374128` |
| `cd backend; uv run --frozen alembic upgrade head --sql` | Passed; offline SQL rendered for the complete chain |
| `cd backend; uv run --frozen alembic upgrade head` | Passed against the dev PostgreSQL database |
| `cd backend; uv run --frozen python -m scout.infrastructure.db.seed` on an already seeded DB | Failed with `UniqueViolationError`, duplicate primary key in `federations` |
| Drop dev `public` schema, then `alembic upgrade head` and `python -m scout.infrastructure.db.seed` | Passed on a clean schema; seed populated the documented reference/model/provenance rows |
| `cd backend; uv run --frozen alembic check` | Passed: `No new upgrade operations detected.` |
| `SC_TEST_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test; cd backend; uv run --frozen pytest -q` | `238 passed, 1 warning in 9.20s` |
| `SC_DATABASE_URL=postgresql+asyncpg://scout:scout@localhost:5432/scout_test; cd backend; uv run --frozen alembic downgrade base` | Passed through all five downgrade steps |
| Same test database, `uv run --frozen alembic upgrade head` after downgrade | Passed through all five upgrade steps |
| Same test database, `uv run --frozen alembic check` | Passed: `No new upgrade operations detected.` |
| `uv venv --python 3.12 ...\scout-phase020-review-venv; uv pip install ... -e C:\Projects\SCOUT\backend[dev]` | Passed in an isolated external environment; pip resolved current `>=` ranges independently of `uv.lock` |
| Isolated Python 3.12 `python -m pytest -q` | `223 passed, 15 skipped, 1 warning in 1.90s` |
| Isolated `ruff check src tests scripts migrations` | Failed with the same 47 errors |
| Isolated `python -m mypy` | Passed: `Success: no issues found in 61 source files` |
| `uv lock --check` | Passed |
| `cd backend; uv build` | Passed; wheel and source distribution built |
| `docker build --no-cache -t scout-api-phase020-review ./backend` | Passed, but the Dockerfile used unpinned `pip install .` and did not include migrations/configuration files |
| `make constitution` | Could not execute: PowerShell reported `make is not recognized` |
| `pre-commit run --all-files` | All hooks were skipped as `(no files to check)` because there are no tracked files |
| `pre-commit run --files backend/src/scout/common/config.py` | Constitution passed; ruff, mypy and pytest failed with `Executable cd not found` |
| `pip-audit --version` | Not available on the host; no dependency audit was personally executed |
| `actionlint --version` | Not available on the host; no live GitHub Actions run exists |

After the successful stack and database validation, a later post-probe `docker compose ps` attempt reported that the Docker Desktop Linux engine named pipe was unavailable and the model re-probe received `ConnectionRefusedError`. This was an environment/daemon interruption after the successful recorded migration and 238-test run, not interpreted as a code-test result.

### Targeted security and behavior probes

1. Inserted two temporary tenant rows and used the seeded admin login against the real FastAPI application:

   ```text
   login 200
   tenant-a 200
   tenant-b 200
   ```

   The same token was accepted for both tenant headers. The temporary rows were deleted afterward.

2. Sent a CORS preflight to the real application:

   ```text
   OPTIONS /v1/auth/login -> 405 Method Not Allowed
   ```

   `SC_CORS_ORIGINS` is configured but `CORSMiddleware` is not installed.

3. Inspected the real OpenAPI path set. It contains only health, login, decisions, audit and provenance routes. The players, clubs, roles, competitions, metrics, model and decision-list routes described in `docs/03-api.md` are absent.

4. Probed model composition with settings `model_version=fallback-version` and a seeded registry model. Before registry initialization, `PipelineRoot.service()` constructed `fallback-version`; the later registry load returned `calibrated-glm-v1`. This is a real code-path difference, not a documentation inference.

5. In a migrated PostgreSQL test schema, as the table owner, executed:

   ```text
   ALTER TABLE audit_events DISABLE TRIGGER USER;
   UPDATE 1
   ALTER TABLE audit_events ENABLE TRIGGER USER;
   SELECT actor ... -> tampered
   ```

   The trigger-based WORM control is bypassable by the owner. The temporary test schema was rebuilt afterward.

6. The seeded metrics query returned 25 rows per player, `sum(minutes)=40500`, and `max(minutes)=1620`. The decision service sums `minutes` over all metric and game-state rows, so it counts the same underlying playing time repeatedly.

## Scoring Rubric

Each category is scored 0-10. `0` means absent or unsafe, `5` means a partial foundation with meaningful evidence, and `10` means a coherent, tested, operationally enforceable capability. The unweighted average is used so a missing frontend is visible but does not hide security and data-integrity failures. A blocking critical/high issue causes NO-GO independently of the numeric score.

| Area | Score | Evidence summary |
|---|---:|---|
| Product foundation | 6/10 | Mission is coherent; decision API lacks cost and constraint inputs and does not use club context or role targets fully |
| Architecture | 6/10 | Modular monolith and dependency direction are sensible; context enforcement and repository boundaries are weak |
| Football domain | 4/10 | Useful reference and identity start; national-team, youth/reserve, registration and temporal semantics are incomplete |
| Database | 3/10 | Migration chain works; constraints, tenant coverage, temporal history and lineage durability are insufficient |
| Security | 3/10 | Password/JWT basics are good; tenant binding, login throttling, revocation, CORS and WORM hardening are missing |
| Tenancy and authorization | 1/10 | Header-selected tenants are not bound to users; only decisions/audit have partial row filters |
| Backend/API | 4/10 | FastAPI composition works for a small surface; contracts, idempotency, filtering, model selection and error consistency are incomplete |
| Frontend | 0/10 | No frontend source, package, build or tests exist |
| CI and developer experience | 3/10 | uv lock/build work; full lint fails, pre-commit is broken on this host, CI skips DB tests, no commit/remote exists |
| Observability and operations | 4/10 | OTel and low-cardinality metrics are useful; lifecycle cleanup, alerts, correlation IDs, runbooks, backups and retention are absent |
| Data governance | 3/10 | Ledger and honest tri-state fields exist; use-policy enforcement, immutable distributions and durable lineage do not |
| Testing | 4/10 | 238 tests pass with PostgreSQL; no golden, performance, concurrency, full API/DB, or tenant-membership tests |
| Scalability | 2/10 | Clear N+1, OFFSET/search, unbounded identity scans and no ingestion/query architecture at stated scale |
| **Repository-wide score** | **33/100** | The score is below the minimum foundation level for Phase 21 |

## Findings Summary

| ID | Severity | Area | Finding | Phase 21 blocking |
|---|---|---|---|---|
| C-001 | Critical | Tenancy/AuthZ | Caller-controlled tenant header is not bound to the authenticated user | Yes |
| C-002 | Critical | Licensing/Governance | Ingest compliance is not purpose-aware and ignores dataset permitted-use policy | Yes |
| H-001 | High | ML/Application | Registry bypass, ignored model selection, and incomplete decision replay contract | Yes |
| H-002 | High | Football/ML | Metric bundles mix competition/version rows and overcount minutes | Yes |
| H-003 | High | Identity | Duplicate matching can false-merge; merges omit important player dependents | Yes |
| H-004 | High | Database | No store-level range/enumeration constraints; provider IDs are polymorphic and unreferenced | Yes |
| H-005 | High | Audit | Owner can disable WORM triggers; concurrent writers can fork the hash chain | Yes |
| H-006 | High | Authentication | JWT authorization is stale after role/deactivation changes; login has no throttle/lockout | Yes |
| H-007 | High | Governance/AuthZ | Provenance rows are globally readable/mutable and mutable in place without version history | Yes |
| H-008 | High | CI/Quality | Required full lint gate fails with 47 errors and CI skips database tests | Yes |
| H-009 | High | Release Governance | No Git history/rollback baseline, missing Phase 020 report, and contradictory completion records | Yes |
| H-010 | High | Scale | Repository N+1 and identity/pagination/search designs do not approach stated scale | Before real volume |
| H-011 | High | Product | Decision request does not represent cost/constraints and the scorer ignores role targets | Before decision expansion |
| H-012 | High | Raw Data | No immutable raw manifest/checksum/object-lake or point-in-time derivation contract exists | Yes |
| H-013 | High | Testing | Most DB integration tests use `create_all`, not the migrated production schema; no real full API E2E | Yes |
| H-014 | High | Domain | Reference model cannot safely represent all required football competition and registration realities | Yes |
| M-001 | Medium | API | No CORS middleware, inconsistent error envelopes, dead documented routes, no idempotency, and weak typed page contracts |
| M-002 | Medium | Operations | Session factory is not disposed at shutdown; readiness probes are sequential; no failure alerting/runbooks/backups |
| M-003 | Medium | Toolchain | Docker/pip images use mutable or unpinned dependency paths; backend image omits migrations and runs as root |
| M-004 | Medium | Data Lifecycle | No retention, export, erasure, or audit-read/auth-event lifecycle implementation |
| M-005 | Medium | Tests | Incomplete provenance test has no meaningful assertion; golden/performance/concurrency coverage is absent |
| M-006 | Medium | Documentation | Duplicate endpoint docs, extra bogus backend env file, stale state/ADR/migration docs, and 14 W5 warnings |
| L-001 | Low | Hygiene | OTel/global process lifecycle and vestigial session context need cleanup after the blocking work |
| L-002 | Low | Upstream | Starlette/httpx deprecation warning and moving `actions/checkout@v7` should be resolved before release |

## Critical Findings

### C-001 - Tenant context is caller-controlled and not user-bound

**Affected files/endpoints/tables:** `backend/src/scout/api/deps.py:86-114`, `/v1/decisions`, `/v1/audit/events`, all provenance writes; `features/auth/infrastructure.py:12-30`; `tenants`, `users`, `user_roles`, `decisions`, `audit_events`.

**Evidence:** `get_tenant_context()` reads `request.headers.get(settings.tenant_header)` and resolves that value as a tenant. It does not accept `CurrentUser`, query a user-tenant membership, or compare the header to a verified claim. The user and role tables have no tenant membership relation. Decision and audit handlers convert the selected header directly into `TenantId` and pass it to repositories.

**Reproduction:** With two temporary tenant rows, the real API accepted one seeded admin JWT for both headers. The exact observed output was `login 200`, `tenant-a 200`, `tenant-b 200`. The audit HTTP test also deliberately uses the same admin token with tenant A and tenant B (`backend/tests/test_audit_http.py:161-175`), which proves only header selection, not membership authorization.

**Impact:** Any authenticated user can select any known tenant ID and operate as that tenant. An admin can create or mutate provenance state while labeling the audit event with an arbitrary tenant. UUIDs reduce accidental discovery but do not provide authorization. This violates BOLA/IDOR and the platform's hard tenant-isolation requirement.

**Recommended fix:** Add an explicit `tenant_memberships` relation with active status and tenant-scoped role grants. Resolve the tenant only after authenticating the user and require an active membership. Prefer a verified tenant claim only as a hint, not as the sole authorization check. Add tenant IDs to every tenant-owned confidential table and use PostgreSQL RLS with a transaction-local tenant setting as defense in depth; do not rely on a client header. Keep genuinely global reference/licensing data in an explicitly separate system-admin context.

**Estimated effort:** 1-2 weeks including schema migration and route-wide policy decisions.

**Required regression tests:** Real PostgreSQL/API test with user A membership and user B membership; same user changing the header must receive 403/404; suspended membership and suspended tenant must deny; test decisions, audits, provenance, identity, raw-object paths, and all future tenant-owned tables; test RLS/application filter disagreement.

### C-002 - Licensing enforcement is not purpose-aware and can permit unlawful use

**Affected files/endpoints/tables:** `backend/src/scout/domain/provenance/entities.py:187-287`, `backend/src/scout/application/provenance.py:277-284`, `backend/src/scout/api/schemas.py:240-248`, `licenses`, `providers`, `datasets`, `lineage_links`.

**Evidence:** `_has_recorded_obligations()` returns true when any one obligation flag is non-null. The compliance builder blocks only unverified provider/dataset, missing attribution, and no recorded obligation. Commercial, AI-training, share-alike and export terms are emitted as restrictions; `dataset.permitted_uses` is never evaluated. `assert_ingest_allowed()` accepts any profile with no blockers and takes no intended-use parameter. The seeded StatsBomb license has attribution true but commercial, redistribution and AI-training rights unknown (`backend/src/scout/infrastructure/db/seed.py:879-893`), while its dataset is marked verified (`:972-990`).

**Reasoning/reproduction:** A verified provider and verified dataset linked to a custom license with `attribution_required=True` and `commercial_allowed=None`, `redistribution_allowed=None`, `ai_training_allowed=None` produces no blocker under the current function. The adapter gate returns successfully even though the downstream action could be commercial model training or export. A dataset with `permitted_uses={"ai_training": false}` is accepted because that dictionary is stored and never read by the compliance calculation.

**Impact:** A future adapter can legally ingest bytes and later expose or train on data for which the contract is silent or prohibitive. This is exactly the accidental mixing/exposure risk the licensing ledger is supposed to prevent. The official StatsBomb repository requires attribution and points users to a custom user agreement; it is not safe to infer commercial, redistribution or AI rights from a community label.

**Recommended fix:** Make policy evaluation purpose-specific: `ingest`, `derive`, `commercial_product`, `model_training`, `export`, and `redistribution` must be explicit decisions. Treat unknown rights as deny for the requested purpose. Compute dataset terms as an intersection that can narrow, never widen, license rights. Require a legal-evidence URI, document digest, effective date and reviewer. Add an immutable distribution/manifest record with SHA-256, size, media type, provider dataset version and retention/license obligations. Make every adapter call the gate before writing a byte and require the gate to return a purpose-bound authorization token.

**Estimated effort:** 1-2 weeks for policy model, migrations, adapter port and legal-review workflow; more if existing data must be reclassified.

**Required regression tests:** Unknown commercial/AI/export rights deny those purposes; `permitted_uses` false denies; NC allows only explicitly noncommercial operations; share-alike/export obligations are enforced, not merely returned as text; provider/license revocation blocks future use; adapter cannot write without a valid purpose-bound gate result; immutable manifest hash and lineage replay are verified.

## High Findings

### H-001 - Model registry is bypassed and decisions are not replay-pinned

**Affected files:** `backend/src/scout/infrastructure/ml/wiring.py:69-107`, `backend/src/scout/api/decisions.py:93-99`, `backend/src/scout/application/decisions/service.py:93-169`, `backend/src/scout/infrastructure/db/models.py:373-450`.

**Evidence:** `PipelineRoot.model()` asynchronously loads the active registry row, but `PipelineRoot.service()` uses `self._model` if initialized and otherwise constructs `_baseline_record(settings)`. No request path guarantees `await root.model()` before a decision. `DecisionOptions.model_version` is accepted by the API and passed into the domain options, but `DecisionService` never uses it. The decision table stores model/training strings but not a registry row, artifact digest, evaluated season, metric row IDs, feature-definition version, or code version.

**Reproduction:** With settings model version `fallback-version` and the seeded registry row `calibrated-glm-v1`, the probe printed `service-before-registry fallback-version fallback-training` and, after explicit registry initialization, `registry-load calibrated-glm-v1 features-2026-01`.

**Impact:** The same process can produce different decisions depending on whether readiness happened first. A decision can be labeled with a version that was not the registry artifact actually used. Historical replay cannot reconstruct the exact inputs or model artifact, invalidating later calibration, backtesting and model governance.

**Recommended fix:** Resolve a specific immutable registry version in the composition root before serving decisions; do not silently fall back outside an explicitly marked development mode. Honor requested versions only by selecting an approved registry record. Persist registry ID, artifact digest, code/feature version, dataset version, competition/season scope and source metric row IDs in the decision/evidence contract. Reject multiple active versions unless a named promotion alias resolves deterministically.

**Estimated effort:** 1-2 weeks.

**Required regression tests:** Registry must be queried before first decision; fallback is rejected in test/production; requested version selects exactly that immutable record; registry mutation after creation does not change replay; a golden decision replays byte-identically from stored source IDs and versions; readiness order does not affect output.

### H-002 - Metric scope/version mixing and repeated minute counts corrupt decisions

**Affected files/tables:** `backend/src/scout/infrastructure/db/repositories.py:282-314`, `backend/src/scout/domain/metrics/envelope.py:209-289`, `backend/src/scout/application/decisions/service.py:138-153`, `player_season_metrics` migration `0001_initial_schema.py:293-352`.

**Evidence:** `SQLMetricRepository.load_bundle()` filters only `player_id` and `season`, although rows also vary by competition, game state, role and `version`. `MetricBundle` has no competition or metric-version dimension and coalesces every matching row. The decision service calculates `total_minutes = sum(m.minutes for m in bundle.metrics)`. The seed contains five metrics across five game-state buckets for each player, each with 1,620 minutes. The actual database probe returned 25 rows per player, `summed_minutes=40500`, `per_state_minutes=1620`.

**Impact:** A player with modest actual coverage can pass the MGU gate because the same minutes are counted once per metric and state. Different competitions, stale definitions and multiple versions can be blended into one feature vector. This silently contaminates xG/xA/xT/VAEP baselines and any later point-in-time model training.

**Recommended fix:** Define the grain explicitly: match/player/action evidence, competition, season edition, stage, dataset version, metric definition version and calculation context. Query exactly one declared scope or aggregate through a versioned calculation job. Store unique match/appearance identifiers and derive minutes from that fact table; never sum repeated dimension rows. Add foreign keys or controlled registry references for metric definitions and versions.

**Estimated effort:** 2-3 weeks before event ingestion.

**Required regression tests:** Multi-competition and multi-version rows cannot coalesce silently; a five-state bundle reports 1,620 underlying minutes, not 8,100 or 40,500; cross-season and post-decision rows are excluded; query scope is mandatory; leakage tests and metric-grain property tests cover later canonical events.

### H-003 - Identity matching can false-merge players and merges omit dependents

**Affected files/tables:** `backend/src/scout/domain/players/identity.py:126-153,216-235`, `backend/src/scout/application/players/service.py:152-270`, `backend/src/scout/infrastructure/db/repositories.py:1186-1225`, `provider_ids`, `player_season_metrics`, `decisions`, `identity_resolutions`.

**Evidence:** `membership_overlap()` treats overlapping membership at the same club as structural identity evidence. Two legitimate teammates can therefore satisfy the structural condition; same name and DOB then becomes `MATCH`. The duplicate scanner loads memberships and provider mappings but not aliases or field confidences. The service's shared-provider shortcut is not reachable in a valid database because `(provider_key, external_id)` is globally unique. `repoint_children()` updates aliases, provider-player mappings, memberships and field confidences only; it omits generic `provider_ids`, season metrics, decisions and any future dependent tables. The self-referential `duplicate_of` pointer has no cycle or self-pointer database check.

**Impact:** A false merge contaminates canonical identity and later metrics. A valid merge leaves performance data and generic provider mappings attached to the secondary row, so canonical player profiles become incomplete while decision rows can preserve the duplicate ID. Cycles or repeated merges can make resolution state ambiguous.

**Recommended fix:** Replace overlapping-team membership with evidence that represents career continuity, transfer/provider agreement and source independence. Treat provider mappings as a separate, validated evidence object rather than relying on an impossible duplicate state. Define a canonical merge graph covering every dependent table, including future event/metric rows, with a reversible merge ledger. Add cycle prevention, distinct-player checks, confidence/range constraints, human-review states and tenant/system authorization.

**Estimated effort:** 2-3 weeks for the current schema; more once event dependents exist.

**Required regression tests:** Two same-name/DOB teammates must remain review/non-match; aliases and field confidence affect candidate scoring; all current and future dependents repoint atomically; merge is reversible from the ledger; cycles/self-merges are rejected; concurrent merge conflicts roll back cleanly.

### H-004 - Database invariants are mostly application-only and provider IDs are not referentially safe

**Affected files/tables:** `backend/src/scout/infrastructure/db/models.py:122-135,159-175,217-274,331-410`, migrations `0001_initial_schema.py` and `0004_player_identity.py`.

**Evidence:** PostgreSQL inspection found no application `CHECK` constraints; only built-in system-domain checks were returned. Floats for confidence, probability, index, reliability, score and CI have no database ranges. Membership end dates, identity resolution distinctness, enum values and duplicate-pointer cycles are not store-enforced. `provider_ids.entity_id` is a polymorphic UUID with no foreign key. The documented database contract says server-side `gen_random_uuid()` (`docs/02-database.md:13`), but `uuid_pk()` uses client-side `default=uuid.uuid4` (`models.py:28-29`).

**Impact:** Direct SQL, bulk ingestion, future worker code or a compromised adapter can persist invalid football and model data that later converters either accept incorrectly or crash on. Orphaned provider IDs and invalid ranges make provenance and identity joins unverifiable.

**Recommended fix:** Add named database checks for all bounded values and enum domains, `end >= start`, distinct resolution players and non-self/cycle-safe merge semantics. Replace polymorphic provider rows with typed bridge tables or a validated registry reference. Align UUID generation policy with the documented contract and migration defaults. Keep domain validation, but treat it as defense in depth.

**Estimated effort:** 1-2 weeks plus a data-cleanup migration.

**Required regression tests:** Invalid direct SQL inserts fail; migration tests enumerate expected checks/FKs; alembic upgrade from empty and downgrade preserve constraints; boundary values and invalid enum values are exercised through both domain and PostgreSQL paths.

### H-005 - Audit WORM is owner-bypassable and the hash chain is race-prone

**Affected files:** `backend/migrations/versions/0002_audit_events_worm.py:32-63`, `backend/src/scout/features/audit/infrastructure.py:57-95,130-147`, `backend/src/scout/features/audit/domain.py:99-132`.

**Evidence:** The migration protects `audit_events` with user triggers. The application role owns the table. As that role, the probe successfully disabled user triggers, updated one audit row and read back `actor=tampered`. Separately, the repository reads latest timestamp and latest hash before insert without an advisory lock, serial column, unique chain position or external anchor. Two sessions can use the same predecessor hash and fork the chain. `verify_chain()` sorts the supplied events before checking, so it cannot detect a caller-side reorder of otherwise unchanged records.

**Impact:** The current documentation overstates store-level WORM. A database owner or migration-level compromise can rewrite audit facts, and concurrent API/worker writers can produce an unverifiable chain. There is no signed chain-head anchor to establish evidence outside the mutable database.

**Recommended fix:** Separate schema/table ownership from the append role; restrict DDL and trigger changes to a deployment role, and use a durable external or independently owned chain-head anchor. Serialize per-tenant append with a transaction advisory lock or a database-assigned sequence and enforce uniqueness. Define what `verify_chain` means for ordered input versus canonical sorting. Audit security events and audit reads as well as business mutations.

**Estimated effort:** 1-2 weeks for current API; more for external anchoring and operations.

**Required regression tests:** Owner/app role cannot disable or replace protection under the deployment privilege model; concurrent multi-session writes remain a single valid chain; chain-head signatures verify; reorder/deletion/edit tests fail; login, role denial, tenant selection, export and audit-read events are recorded without secrets.

### H-006 - Session authorization is stale and login is not protected against automated attacks

**Affected files:** `backend/src/scout/features/auth/application.py:42-50`, `features/auth/tokens.py:51-90`, `backend/src/scout/api/deps.py:154-179`, `backend/src/scout/api/auth.py:23-34`, `backend/src/scout/common/config.py:47-73,134-142`.

**Evidence:** Roles are copied into the JWT at login. Protected requests verify signature/claims but do not reload the user, active status, tenant membership or current roles. `jti` is issued but no revocation store or logout endpoint exists. The rate limiter is used only by `authorize_token`; `/v1/auth/login` has no limiter or account-aware lockout. The known JWT placeholder is accepted whenever the environment is not explicitly `production`.

**Impact:** A deactivated or demoted user retains permissions for the token TTL. Login can be used for unlimited Argon2 work and password guessing. A misconfigured deployment that omits `SC_ENVIRONMENT=production` accepts a public signing key.

**Recommended fix:** Add Redis-backed atomic login throttling by IP and account identifier, failed-attempt monitoring and a safe lockout policy. Add short-lived access plus rotatable refresh sessions, revocation/introspection on security-sensitive paths, and post-issuance status/role checks where required. Fail closed for deployment environments: production credentials and a non-placeholder signing key must be explicit. Do not claim `kid` rotation until key storage and dual-key validation exist.

**Estimated effort:** 1-2 weeks for the current auth surface.

**Required regression tests:** Login returns 429 under abuse; per-account throttling works across IPs/workers; disabled/demoted users lose access after policy-defined propagation; logout/revocation rejects the token; missing environment and placeholder secrets fail in deployment mode; timing and generic error behavior are measured.

### H-007 - Provenance records are globally exposed and mutable in place

**Affected files/tables:** `backend/src/scout/api/provenance.py:149-248,254-436`, `backend/src/scout/application/provenance.py:43-84,168-186,242-265,302-325`, `backend/src/scout/infrastructure/db/models.py:452-536`, `repositories.py:496-703`.

**Evidence:** Provenance read routes require only authentication and no tenant context. Write routes use the header only to label an audit event; service/repository operations have no tenant parameter. License/provider/dataset saves overwrite rows by ID, and verification updates the same record. Provider verification evidence is accepted as an input but is not stored as a durable evidence reference. Lineage is not immutable.

**Impact:** A tenant admin can mutate a global dataset/license record used by other tenants, while ordinary authenticated users can enumerate the entire provider/license catalog. An audit event does not constrain the underlying global change. In-place changes erase the terms that applied to earlier ingestion.

**Recommended fix:** Decide explicitly whether this is a global platform catalog or tenant-owned data. If global, expose it only through a platform-system-admin policy and separate it from tenant roles. Version licenses, provider reviews and dataset distributions immutably; append verification evidence and effective dates instead of overwriting. If tenant-owned, add tenant ownership and filters everywhere.

**Estimated effort:** 1-2 weeks for policy/schema and API changes.

**Required regression tests:** Non-system tenant users cannot read/write global governance records; version history is append-only; previous compliance profiles remain reproducible; provider verification evidence is retained; cross-tenant API tests cover every provenance route.

### H-008 - Required quality gates are false or incomplete

**Affected files:** `.github/workflows/quality-gates.yml:27-45`, `Makefile:27-39`, `backend/pyproject.toml:47-53`, `backend/tests/conftest.py:24-35`, current migration/domain/test files reported by ruff.

**Evidence:** The required full command `uv run ruff check src tests scripts migrations` failed with 47 errors. Phase 019 reports only `ruff check src --fix` and reports three mypy errors, while later state files claim clean gates. The GitHub job creates no PostgreSQL service and sets no `SC_TEST_DATABASE_URL`, so all 15 DB-gated tests skip in CI. There is no dependency, secret, SAST, migration-upgrade or Docker build scan in the workflow. `make constitution` cannot run on this Windows developer environment because GNU make is absent, and the local pre-commit commands use a literal `cd` executable.

**Impact:** A red local gate is being described as green; CI does not exercise migrations, WORM, repositories or real PostgreSQL; local pre-commit does not protect contributors. This is a direct false-completion/reproducibility failure.

**Recommended fix:** Make the exact full lint/type/test/migration commands the source of truth and repair all 47 errors. Add a PostgreSQL service and run migration-based integration tests in CI. Add dependency/SAST/secret/IaC/container scanning, build and OpenAPI checks. Fix pre-commit with `working_dir`-safe commands or wrapper scripts and support Windows/Unix explicitly. Make branch protection a verified repository setting.

**Estimated effort:** 3-7 days for gates; longer for security tooling and CI database setup.

**Required regression tests:** CI runs the same commands with zero skipped integration tests; a deliberately broken migration fails; a dependency/secret fixture is detected; pre-commit runs at least one real file; lint covers generated migrations and all tests.

### H-009 - There is no rollback baseline and completion records contradict the tree

**Affected files:** Git repository state; `PROJECT_STATE.md:7-20,52-67`; `docs/phases/PHASE-017.md:59-65`; `docs/phases/PHASE-018.md:69-75`; `docs/phases/PHASE-019.md:105-126`; `ARCHITECTURE.md:19-32`; `docs/02-database.md:100-130`; `DECISIONS/README.md:47-51`; `REQUIREMENTS_TRACEABILITY.md:22-28,46-50`.

**Evidence:** There are no commits or remote. Project state says current phase 017 while the tree contains 018/019 work and no Phase 020 report. Phase reports disagree on test/mypy status. The ADR index lists accepted ADR-013, ADR-018 and ADR-019, but those files do not exist. Architecture/database docs still describe the 0001-0002/16-table state, while the actual head is `420121374128` with 31 application tables. The traceability ledger says provider licensing is pending while Phase 019 says it is implemented, and says audit on every mutation/inference is done although the phase explicitly audits only decision creation plus provenance writes.

**Impact:** Reviewers cannot determine which state was accepted, cannot roll back to a phase boundary, and may build Phase 21 against stale schema/contract assumptions. This undermines the audit protocol itself.

**Recommended fix:** Create an initial signed/approved commit before further phase work, establish a remote and required status checks, reconcile all memory documents, add missing ADR files or remove index claims, create the Phase 020 report, and make the constitution checker validate index entries and required report/state consistency.

**Estimated effort:** 1-3 days for reconciliation and repository setup; ongoing process enforcement.

**Required regression tests:** CI checks report numbering, ADR index/file equality, migration head/table count, traceability statuses and documented command output; every phase has a reviewable commit/tag and rollback note.

### H-010 - Repository query patterns do not match the stated scale

**Affected files:** `backend/src/scout/infrastructure/db/repositories.py:247-275,405-446`, `:140-159`, `backend/src/scout/application/players/service.py:152-196,209-222`.

**Evidence:** Role listing hydrates requirements with one query per role. Decision listing loads evidence with one query per decision. Player search uses `%q%` `ILIKE`, a count subquery and OFFSET pagination without a search index. Duplicate scanning rejects more than 5,000 players, loads all memberships/provider mappings, and performs two player lookups per candidate pair; common-name token buckets remain quadratic.

**Impact:** Decision lists, role catalogs and identity resolution degrade linearly or quadratically as the declared 10M-player/500-competition target is approached. A modular monolith is not the problem; unbounded access patterns are.

**Recommended fix:** Add batch loaders/joined queries and query-count assertions, keyset/cursor pagination, bounded count strategies, search indexes, streaming/batched identity jobs and a separate analytical query path. Keep PostgreSQL OLTP for bounded curated reads and move event/metric scans to the planned columnar layer before volume arrives.

**Estimated effort:** 2-4 weeks across the query and ingestion milestones.

**Required regression tests:** Query-count tests for role/decision list, EXPLAIN plans at representative sizes, cursor stability, bounded memory identity scans, and load tests for 100k/1M/10M provider records.

### H-011 - The implemented decision does not represent the stated product question

**Affected files:** `backend/src/scout/api/schemas.py:54-65`, `backend/src/scout/application/decisions/service.py:104-113`, `backend/src/scout/infrastructure/ml/rules_scorer.py:31-51`, `backend/src/scout/domain/clubs/entities.py:37-49`, `domain/roles/entities.py:28-43`.

**Evidence:** `DecisionCreateRequest` contains club/player/role/season/options but no transfer cost, wage, contract, budget or sporting constraints. The service loads club and player only to check existence; their budget, tactical system, contract and identity are not used. `RoleRequirement.target` is declared but the rules scorer compares percentiles and never uses `target`.

**Impact:** The endpoint emits a recommendation, but it cannot answer "at this cost, under these constraints". Later fair-value, risk and projection models would inherit a decision record whose core context was never modeled.

**Recommended fix:** Introduce a versioned `DecisionContext` containing transfer cost/wage/contract horizon, budget, squad constraints, target competition, role version and explicit uncertainty. Use club/player context and role targets in rules/model features. Preserve the context snapshot in the decision record.

**Estimated effort:** 1-2 weeks before building shortlisting or transfer-risk features.

**Required regression tests:** Cost/budget constraints alter or abstain the verdict; target direction behavior is tested; context is persisted/replayed; missing financial or sporting evidence produces an explicit insufficient-data result.

### H-012 - No immutable raw-data or point-in-time derivation foundation exists

**Affected files:** `backend/src/scout/common/config.py:59-65`, `backend/src/scout/infrastructure/db/models.py:521-536`, `DATA_SOURCES.md:17-23`, `DATA_DICTIONARY.md:37-40`, `docs/domain-map.md:121-125`.

**Evidence:** The repository has configuration for an object store but no provider adapter, raw manifest model, checksum, immutable object policy, event schema, transformation activity, input/output lineage or point-in-time join implementation. `LineageRow` stores only `dataset_id`, `artifact_type`, arbitrary `artifact_ref` and creator. The raw store policy explicitly requires checksummed immutable payloads, but no code enforces it.

**Impact:** Phase 21 can easily land bytes without a durable identity, license, hash, acquisition time, effective date or reproducible transformation chain. Later xG/xA/xT/VAEP and ML backtests would be unable to distinguish raw revisions or prevent future leakage.

**Recommended fix:** Make the Phase 21 ingestion contract a prerequisite: immutable distribution/manifests, content hashes, provider/license/purpose authorization, acquisition and effective timestamps, canonical event IDs, schema version, source offsets, quarantine, retention and PROV-style activity lineage. No adapter may write directly to curated tables.

**Estimated effort:** 2-4 weeks before StatsBomb ingestion.

**Required regression tests:** Raw payload byte immutability, hash mismatch quarantine, duplicate delivery idempotency, legal-gate-before-write, lineage replay from raw to derived metric, and as-of queries that exclude future information.

### H-013 - Integration tests use a different schema than the deployed migration chain

**Affected files:** `backend/tests/conftest.py:24-35`, `backend/tests/test_migrations.py:91-141`, `backend/tests/test_audit_repository.py:111-136`, `docs/02-database.md:125-131`.

**Evidence:** Most DB fixtures drop the schema and call `Base.metadata.create_all()`. Only `test_migrations.py` runs Alembic and checks WORM triggers. Therefore repository/audit tests run without the deployed trigger DDL; the audit tamper test can update the row directly because its fixture has no WORM trigger. HTTP tests override root/session/tenant dependencies and do not run the real route against PostgreSQL.

**Impact:** Passing repository and HTTP tests do not prove behavior against the migration-built schema or real API composition. Migration drift, trigger behavior, transaction commits and dependency ordering can regress without the full test suite detecting it.

**Recommended fix:** Use a migration-applied test database for integration tests, or explicitly install all non-metadata DDL in the fixture. Add a real TestClient/API suite backed by PostgreSQL, seed and tenant memberships. Keep `create_all()` only for fast unit adapter tests.

**Estimated effort:** 1 week.

**Required regression tests:** Every repository test class runs once against `alembic upgrade head`; real decision/audit/provenance HTTP flow uses the same schema; WORM and RLS policies are tested in that path; CI runs this suite with zero skips.

### H-014 - Football reference model is not ready for the required competition universe

**Affected files/tables:** `backend/src/scout/domain/reference/entities.py:45-94,135-176`, `domain/competitions/entities.py:11-23`, `domain/players/entities.py:104-133`, `infrastructure/db/models.py:55-95,137-175,217-236`, migrations `0003_football_reference_data.py:101-204`.

**Evidence:** Gender is only male/female; competition domain is an unconstrained string and there is no explicit national-team competition model. Players have one free-text nationality and position. Clubs have one optional competition and a boolean `is_national`. Membership kind has contract/loan/youth but no reserve team, national-team registration, parent club, loan origin, registration period or transfer transaction. Competition and club country fields remain text despite country reference tables. Current-state market/contract/club assignments have no valid-time history.

**Impact:** Ingesting women, youth, reserve, national-team and loan data will require semantic migrations rather than simple adapters. A player can be represented only with lossy scalar fields, and historical membership/competition context cannot be reconstructed point-in-time.

**Recommended fix:** Define canonical team, competition edition, stage, participation/registration and player-membership concepts with gender/age level/team type, parent/loan relationships, valid-time intervals and source confidence. Replace duplicated country strings with reference IDs where applicable and preserve aliases/dual nationality.

**Estimated effort:** 2-4 weeks before broad provider coverage.

**Required regression tests:** Club and national-team participation, women's and men's same-name competitions, youth/reserve records, overlapping loans/registrations, competition format changes by season, transfer history and as-of membership queries.

## Medium and Low Findings

### M-001 - API and frontend contract is incomplete

`CORSMiddleware` is absent from `backend/src/scout/api/main.py:41-65` even though `SC_CORS_ORIGINS` exists. The real preflight returned 405. `api/schemas.py:156-160` uses `list[object]`; error handling is flat for `ScoutError` but nested under `detail` for dependency `HTTPException`s. Invalid provenance enum filters can raise raw `ValueError` rather than a structured 422. Decision creation has no idempotency key, ETag/concurrency condition or list endpoint. No frontend directory, package manifest, component, accessibility test or loading/error state exists. The absence is correctly future scope, but it receives no implementation credit.

### M-002 - Lifecycle and operations controls are incomplete

`main.py:32-39` shuts down telemetry but never disposes the global `SessionFactory`. `health.py:60-65` awaits DB, Redis and model probes sequentially, so three two-second timeouts can consume roughly six seconds. `metrics.py:33-44` records no metric when `call_next` raises. There is no request ID, failure alert, backup/restore proof, retention worker, runbook or production deployment manifest.

### M-003 - Container and dependency reproducibility is weaker than stated

`docker-compose.yml:64-72` uses `minio/mc:latest`. `backend/Dockerfile:1,8-12` uses a moving `python:3.12-slim`, upgrades pip and installs unpinned `>=` dependencies without the lockfile; it runs as root, has no healthcheck, and copies neither migrations nor `alembic.ini`. The compose stack does not include the API service. These are acceptable local-development shortcuts only when clearly separated from a production build.

### M-004 - Retention, erasure and audit scope are not implemented

The classification documents retain audit for seven years and prompts for 30 days, but no retention/erasure/export job or policy exists. The audit phase explicitly limits events to `decision.created` and provenance writes. Auth failures, authorization denials, audit reads, exports and identity changes are not part of the immutable trail. This is a governance gap, not evidence that every mutation is audited.

### M-005 - Test quality has concrete gaps

`backend/tests/test_provenance_service.py:306-317` contains an incomplete test that creates a value and makes no assertion. No golden record files or performance tests exist despite the contracts in `docs/05-testing.md`. There are no concurrent audit tests, no real provenance HTTP/repository tests, no player identity service tests, no reference repository/API tests, and no test for `model_version` selection or tenant membership.

### M-006 - Documentation and static-hygiene drift is material

`backend/.env.example` contains `SC_BOGUS_KEY=1`, while the actual settings contract is anchored to the root `.env.example`. `backend/ENDPOINT_DOCS.md` claims CORS support although no middleware exists and lists only health/login, while root `ENDPOINT_DOCS.md` is a separate inventory. The current constitution emits 14 W5 warnings. The ADR index lists files that do not exist. These issues are not merely stylistic because they affect setup, security review and migration decisions.

### L-001 - Minor maintainability debt

`SessionFactory._context` is vestigial (`infrastructure/db/session.py:41-45`). `Percentage` is duplicated in `scout.shared` and the metric envelope. The repository and ORM files are large cross-context modules. Clean these after the blocking contracts are fixed rather than introducing microservices.

### L-002 - Upstream/tooling warnings

The test suite emits a Starlette/httpx deprecation warning. The workflow SHA-pins setup-uv but uses moving `actions/checkout@v7`. The current host lacked actionlint and pip-audit, so these were not independently verified here.

## Architectural Strengths Worth Preserving

- A modular monolith is the right deployment shape for one team and a domain that is still discovering stable boundaries. Do not split the nine documented contexts into services yet.
- The charter has a clear decision question, explicit non-goals and a strong separation between observed performance, fit, transferability, value and risk.
- `domain` is substantially free of I/O/ORM/HTTP concerns, and application ports make the decision engine testable.
- ADR-012's single async session/metadata choice is simpler than the earlier dual-session design. The clean Alembic upgrade/downgrade probe supports keeping it.
- Argon2id hashing and algorithm-pinned JWT verification with issuer/audience/expiry claims are useful foundations, subject to the tenant/session fixes.
- The audit event has structured actor/action/target/change fields, same-transaction intent and a hash-chain concept. Keep the event shape while hardening ownership, concurrency and anchoring.
- The provenance design correctly records uncertainty for custom agreements instead of pretending StatsBomb is a stock CC license.
- OTel metrics use bounded labels and readiness degrades rather than crashing when dependencies fail.
- The domain and integration tests have already found real FK ordering, commit, trigger and API-ID bugs. Preserve that validation culture, but make it run in CI and against the deployed schema.

## Premature Abstractions to Remove or Defer

- Do not introduce microservices for the nine bounded contexts. Enforce contracts inside the monolith first.
- Defer Celery/worker abstractions and the `celery` dependency until a real ingestion/job use case exists; the current worker target is a no-op.
- Keep local MLflow/OTel infrastructure if it accelerates development, but do not treat configured endpoints as integrated model governance or production observability.
- Replace broad `dict[str, object]` policy/config fields with typed, versioned policy objects before adding provider adapters.
- Consolidate duplicate shared value objects and reduce the god-sized cross-context repository/model modules after domain contracts stabilize.
- Do not add a generic provider enum as the identity boundary; providers must be registry records with namespace, contract and licensing state.

## Missing Foundations That Block Phase 21

1. Authenticated user-to-tenant membership and default-deny tenant policy.
2. Purpose-aware licensing authorization with immutable legal evidence and a gate that executes before raw writes.
3. Immutable raw distribution/manifests with checksums, dataset version, acquisition/effective time and durable lineage.
4. Canonical event/appearance grain and metric scope that prevents competition/version mixing and future leakage.
5. Deterministic model registry selection and decision replay references.
6. Canonical identity merge semantics covering all dependents and independent structural evidence.
7. Database checks/FKs/temporal constraints for direct SQL and bulk ingestion safety.
8. CI that runs migrations and all integration tests, plus a passing complete lint gate, scans and a rollback commit baseline.
9. Real API authorization tests against PostgreSQL, including tenant membership, provenance, audit and login abuse.
10. Explicit data retention, deletion, export and audit anchoring policy.

## Internet Verification

Internet access was available. The following primary or official sources were fetched and reviewed on 2026-08-06:

- FastAPI, "CORS (Cross-Origin Resource Sharing)": `https://fastapi.tiangolo.com/tutorial/cors/`. Confirms that browser clients with Authorization headers require configured `CORSMiddleware` and explicit allowed origins/headers.
- OWASP API Security Top 10 2023: `https://owasp.org/API-Security/editions/2023/en/0x11-t10/`. Used for BOLA, broken authentication, unrestricted resource consumption, SSRF, security misconfiguration and inventory framing.
- OWASP Multi-Tenant Application Security Cheat Sheet: `https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html`. Confirms tenant context must be bound to the authenticated session and client-supplied tenant IDs must not be trusted alone.
- OWASP Authorization Cheat Sheet: `https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html`. Used for deny-by-default, per-request object authorization, ABAC/ReBAC considerations and authorization tests.
- OWASP Authentication and Session Management Cheat Sheets: `https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html` and `https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html`. Used for login throttling, session lifecycle, revocation and generic authentication failure handling.
- PostgreSQL 18 documentation, row security: `https://www.postgresql.org/docs/current/ddl-rowsecurity.html`, and constraints: `https://www.postgresql.org/docs/current/ddl-constraints.html`. Used to verify RLS default-deny/owner caveats, `FORCE ROW LEVEL SECURITY`, foreign keys, checks and exclusion constraints.
- Alembic 1.19, autogenerate: `https://alembic.sqlalchemy.org/en/latest/autogenerate.html`. Confirms autogenerate/check limitations and that manual review is required; trigger/function DDL is not represented by ORM metadata.
- SQLAlchemy 2.0 asyncio documentation: `https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html`. Used to verify the single request-scoped async session direction and concurrency constraints.
- W3C PROV-O Recommendation: `https://www.w3.org/TR/prov-o/`. Confirms the Entity/Activity/Agent and used/generated/derived model needed for durable transformation lineage.
- W3C DCAT v3 Recommendation: `https://www.w3.org/TR/vocab-dcat-3/`. Confirms dataset/distribution distinction, versioning and distribution checksum metadata.
- Official StatsBomb/Hudl open-data repository and README: `https://github.com/hudl/open-data` and `https://raw.githubusercontent.com/hudl/open-data/master/README.md`. Confirms the official attribution/logo requirement and the linked custom `LICENSE.pdf`; no stock CC license was assumed.
- Creative Commons license overview: `https://creativecommons.org/share-your-work/cclicenses/`. Used to verify commercial, attribution, noncommercial and share-alike distinctions.
- MLflow Model Registry documentation: `https://mlflow.org/docs/latest/ml/model-registry/`. Used to compare the implemented registry metadata with versioning, aliases, lineage and lifecycle expectations.
- Astral uv GitHub Actions guide: `https://docs.astral.sh/uv/guides/integration/github/`. Used to verify frozen/locked uv workflow expectations and current pin examples.

## Claude Audit Reconciliation

No Claude audit report was present in the shared workspace, so there are no Claude findings to classify without fabricating a source. The detailed availability and classification record is in `docs/audits/PHASE-020-AUDIT-RECONCILIATION.md`.

## Prioritized Remediation

The actionable backlog, with owners, effort and acceptance tests, is in `docs/audits/PHASE-020-REMEDIATION-BACKLOG.md`. P0 items must be fixed before any Phase 21 implementation. P1 items must be scheduled before provider adapters or canonical analytics are accepted.

## Explicit Go/No-Go Decision

**NO-GO - Phase 21 is blocked until the P0 remediation items are fixed and independently revalidated.**

This decision is required by the review rules because there is a confirmed critical tenant-authorization issue, a critical licensing/provenance enforcement gap, a false/incomplete quality-gate claim, and a foundation design that can silently corrupt future metric and ML data. The clean migration chain and 238 passing DB-gated tests are positive evidence, but they do not override those blockers.
