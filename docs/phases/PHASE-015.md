# FAZ 015 — Audit Logging (Audit Trail)

**Status:** COMPLETE · **Date:** 2026-08-06
**Scope (ROADMAP):** REQ-SEC-002 — an append-only, tenant-scoped, tamper-evident
audit trail over every mutation, recorded at mutation time and readable through
a gated, queryable API.
**Prereqs:** FAZ 014 (authorization) · **Next:** FAZ 016 (Database Conventions)

---

## 1. Objective

The threat model's R (repudiation) row and REQ-SEC-002 required audit-event
persistence on mutations; SECURITY.md gap #3 tracked it as "append-only intent
in schema" — an `AuditEventRow` placeholder existed but no event was ever
written. This phase turns the placeholder into a real trail (R2026-013):
structured facts (who/what/when/target/change), write-once by construction, and
a per-tenant SHA-256 chain that makes tampering *provable*, not just prohibited.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-015-01 | Self-contained **`features/audit`** generic subsystem (`domain` / `ports` / `application` / `infrastructure`), mirroring tenants/auth; the ORM lives inside the feature | Domain-map §"generic subsystems"; constitution R1 — `AuditEventORM` moves out of `infrastructure/db/models.py` (UserORM/TenantORM precedent), one Base/metadata intact (ADR-012) |
| D-015-02 | **Append-only surface**: `AuditRepository` exposes `record` + `list` only — no update/delete/upsert; DB-level WORM/revoke deferred to FAZ 016 | R2026-013: a log that can be edited is not a log; an app that can't mutate is the immediate defense, `verify_chain` makes any store-level edit detectable |
| D-015-03 | **Per-tenant SHA-256 chain**: `event_hash` covers the canonical event incl. `prev_hash`; events chain head-to-tail per tenant; `verify_chain(events)` recomputes and re-checks | R2026-013: hash chaining turns tampering from "forbidden" into "provable"; per-tenant chains keep at the model's scoping story |
| D-015-04 | **Strictly-increasing per-tenant `created_at`** as the ordering oracle; the repo bumps a tied timestamp by 1 µs instead of trusting the wall clock | Found in MACHINE-VALIDATION: equal-microsecond timestamps make insertion order ambiguous and the chain undecidable; a monotonic clock is deterministic (single-writer; distributed writers need an adapter, FAZ 020) |
| D-015-05 | Audit is recorded **in the same request-scoped session as the mutation** (decision.create → `root.audit(session).record(...)`), so event + decision commit atomically; the decision engine itself stays engine-pure | R2026-013 atomicity; matches the "audit pattern per endpoint" discipline in the threat model's escalation row |
| D-015-06 | Read surface is **admin-only and tenant-scoped**: `GET /v1/audit/events` behind `require_any_role(admin)` + the FAZ 014 tenant boundary; paged; filters on action/actor/entity_type | R2026-013: the trail concentrates sensitive who-did-what evidence; reads are themselves privileged |
| D-015-07 | Scope: **decision.created** events only; auth/Z and session events deferred | AuthZ/login systems are not mutations; `tenant_id` stays NOT NULL; fabricated-row coverage is tracked in the THREAT_MODEL T row rather than gold-plated now |

## 3. Implementation

- **`features/audit/__init__.py`** — subsystem doc.
- **`features/audit/domain.py`** — `AuditEvent` (tenant_id, actor, action,
  entity_type, entity_id, before, after, prev_hash, event_hash, created_at),
  `AuditPage`, `compute_event_hash` (canonical `sort_keys` JSON payload),
  `verify_chain` (strictly-increasing `(created_at, id)` order + linkage).
- **`features/audit/ports.py`** — `AuditRepository` ABC: `record`, `list`
  (D-015-02).
- **`features/audit/application.py`** — `AuditService.record` (builds the full
  fact incl. the UTC timestamp) + `list` with filters.
- **`features/audit/infrastructure.py`** — `AuditEventORM(TimestampMixin, Base)`
  with `tenant_id` FK->tenants (RESTRICT), `entity_type`/`before`/`after`,
  `prev_hash`/`event_hash`, indexes `ix_audit_tenant_created` +
  `ix_audit_entity`; `SQLAlchemyAuditRepository` lays the chain down at insert
  (D-015-03/04).
- **`infrastructure/db/models.py`** — `AuditEventRow` **removed** (R1).
- **`api/decisions.py`** — after a successful create, records
  `action="decision.created"`, `entity_type="decision"`,
  `actor=user.subject`, `after={`club/player/role/verdict/score/probability/
  confidence/model_version/data_quality}`.
- **`infrastructure/ml/wiring.py`** — `PipelineRoot.audit(session)` →
  `AuditService(SQLAlchemyAuditRepository(session))`.
- **`api/audit.py`** — `GET /audit/events` (admin-only, tenant-scoped,
  filters, limit/offset, newest-first) → `AuditPageResponse`.
- **`api/schemas.py`** — `AuditEventResponse` (exposes `prev_hash`/
  `event_hash` so clients can verify), `AuditPageResponse`.
- **`api/main.py`** — `audit_router` included at the API prefix.
- Tests: `test_audit_application.py` (5 unit), `test_audit_http.py` (8),
  `test_audit_repository.py` (3 DB-gated); `test_authz_http.py` FakeRoot
  gained an `audit()` stub.

## 4. Validation

- Gates (2026-08-06): ruff clean, mypy clean (**51 files**), **144 tests
  passed** (136 unit + 8 DB-gated against live `scout_test`), constitution
  `0 fail(s), 0 warn(s)`.
- **Live E2E (scout_test, real PG via TestClient)**: login admin → 200;
  `POST /v1/decisions` 201; `GET /v1/decisions/{id}` 200; `GET /v1/audit/events` 200
  with exactly the `decision.created` event (actor = token subject, entity_id =
  the new decision, event_hash set); `verify_chain` over the read trail **True**;
  scout token on the audit endpoint → **403**.
- **Tamper detection**: integration test edits the middle event's stored
  `after` JSON directly in SQL; `verify_chain` over the reloaded rows → **False**.
- **Tenant isolation**: events written under tenant A are invisible to B's
  `list` (HTTP-fake test + DB integration); audit index scoped by tenant.

### Issues found during VALIDATE

1. **Hash/timestamp mismatch on create.** The application-generated
   `created_at` was hashed over its own timestamp while the DB generated
   the stored one via `server_default` — a read-back never matched.
   Fix (D-015-04): the repository **owns** `created_at` (Python UTC, monotonic)
   and inserts it; `server_default` is only a safety net.
2. **Chain-order ties** the moment two events share a microsecond.
   Fix: the strictly-increasing per-tenant clock plus a matching
   `(created_at, id)` sort in `verify_chain` (insert-time tie-break mirrored).
3. **Testing honesty**: the faking repo in unit tests initially skipped hash
   computation, making the chain test meaningless; it now mirrors the SQL
   repository's monotonic clock and `last-hash` selection.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-15-01 | Immutability is app-surface only; no DB WORM/privilege revoke or chain-head signing yet | FAZ 016 (Alembic) can add revoke on `audit_events`, triggers banning UPDATE/DELETE, and periodic head-anchor; `verify_chain` already proves any successful tamper |
| SR-15-02 | Chain ordering assumes a single writer per tenant (monotonic clock may race) | Correct for this phase; documented; per-tenant advisory locking if multi-process writers arrive (FAZ 020/orchestration) |
| SR-15-03 | Only `decision.create` is audited; login/authZ events, reads, exports are not | Deliberate scope (D-015-07); noted in THREAT_MODEL R row and PROJECT_STATE open items; adding one is one `record()` call site |
| SR-15-04 | `updated_at` (TimestampMixin) exists on an append-only row | R2-mandated mixin; semantically inert (nothing updates it); harmless |
| SR-15-05 | Audit read exposes `before`/`after` snapshots unredacted; retention window unset | Today's snapshots are derived decision scores (no PII); retention + redaction/export discipline with the exporter (FAZ 038+ / data governance) |

## 6. Risk Impact

- **REQ-SEC-002 done**: append-only trail, per-tenant chain, tamper proof,
  audit-on-create live E2E.
- **THREAT_MODEL**: R (repudiation) → `[existing]` for decision mutations;
  R row notes "authZ/session events on the trail are follow-up" (SR-15-03).
- **SECURITY.md → v0.5**, gap #3 closed. New tracked items: DB-level
  immutability (RISK-018, FAZ 016), single-writer concurrency
  (RISK-019, FAZ 020/orchestration).

## 7. Artifacts

- Research **R2026-013** (append-only/WORM, tamper-evidence via hash chains,
  structured who/what/when, same-transaction writes, GDPR Art. 30).
- Code: `features/audit/{__init__,domain,ports,application,infrastructure}.py`,
  `api/{decisions,audit,main,schemas}.py`, `infrastructure/ml/wiring.py`,
  `infrastructure/db/models.py`.
- Tests: `test_audit_application.py`, `test_audit_http.py`,
  `test_audit_repository.py`.
- Docs: `SECURITY.md` (v0.5), `docs/THREAT_MODEL.md`,
  `REQUIREMENTS_TRACEABILITY.md`, `RISK_REGISTER.md`, `PROJECT_STATE.md`,
  `ROADMAP.md`, `CHANGELOG.md`.