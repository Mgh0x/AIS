# SECURITY (v0.7 — FAZ 020 tenant/session/licensing remediation)

> Security reference. Threat model + controls: `docs/THREAT_MODEL.md`.
> Data grading + handling rules: `DATA_CLASSIFICATION.md`. FAZ 020 hardened
> authorization; **FAZ 015 shipped the audit trail (REQ-SEC-002)**; **FAZ 016
> added the Alembic migration layer + store-level audit WORM (DB triggers)**;
> FAZ 097 runs OWASP-aligned hardening + scanning.
>
> **Rate limiting (corrected 2026-08-07, Phase 20.1 — this line previously,
> incorrectly, said "FAZ 020 moves rate limiting to Redis"; it does not)**:
> `api/deps.py::RateLimiter` is an **in-memory, single-process token bucket**
> keyed on `request.client.host`. It does **not** read `X-Forwarded-For` or
> any other proxy header — behind a load balancer or reverse proxy, every
> request would appear to originate from the proxy's IP, collapsing every
> caller into one shared bucket (or, if the proxy IP itself is trusted
> without validation, trivially spoofable via a forged header once one *is*
> read). It is **not distributed**: with more than one API process/replica,
> each process enforces its own independent limit — an attacker spread
> across N processes gets N× the intended budget. The `_hits` dict never
> evicts keys, only trims each key's own deque — a long-lived process seeing
> many distinct source IPs accumulates unbounded dict entries (a slow memory
> growth path, not an immediate DoS but a real one under sustained diverse
> traffic). **This is a real, current limitation, not merely a documentation
> gap**: it is adequate for a single-instance dev/demo deployment and
> nothing beyond that. **Production replacement gate (tracked RISK-016,
> required before any multi-instance or internet-facing deployment)**: a
> Redis-backed distributed limiter, explicit `X-Forwarded-For`/`Forwarded`
> parsing with a configured trusted-proxy allowlist (never trust an
> unvalidated client-supplied header), and key eviction/TTL to bound memory.
> None of this exists yet.

## Current posture (as shipped in foundation)
- **Auth (FAZ 013/020)**: `POST /v1/auth/login` issues JWTs via `TokenService` —
  pinned HS256 (never reads `alg` from header), `kid` header, `iss`/`aud`
  pinned, `sub`/`jti`/`iat`/`nbf`/`exp` all required, 10 s clock-skew leeway,
  TTL from `SC_JWT_TTL_MINUTES`. Passwords stored as Argon2id
  (m=65536 KiB / t=3 / p=4 — OWASP 2026 baseline). Anti-enumeration: unknown
  email and wrong password return the identical 401 body. Inactive users get
  403. `authorize_token` verifies the active user, current database roles and a
  server-side `auth_sessions` row; `POST /v1/auth/logout` revokes the JTI.
  Login and bearer requests have a process-local throttle pending Redis
  distribution.
  `SC_JWT_SECRET` enforced ≥ 32 bytes. Defaults are dev-only — **never** used
  in prod.
- **Authorization (FAZ 014/020)**: canonical roles `scout < analyst < lead <
  admin` plus exact `platform_admin` (`features/auth/roles.py`) with hierarchy
  inheritance — holding
  `analyst` grants `scout`, and so on; checks are deny-by-default (unknown
  roles never escalate). `require_any_role(*roles)` gates routes; decision
  creation requires `analyst`+ and reads require any authenticated role.
  The BC-1 header is only a tenant selector after the authenticated user has an
  active `tenant_memberships` row. Decisions remain tenant-scoped at the data
  layer, and an unbound tenant returns 403. Every decision persists its owning
  `tenant_id` (FK to `tenants`, RESTRICT) and creator (`created_by` = token
  subject).
- **Audit trail (FAZ 015)**: `features/audit` generic subsystem —
  structured facts (tenant_id, actor, action, entity_type/entity_id,
  before/after, created_at) recorded **in the same transaction as the
  mutation** (decision.create is the first audited event). Append-only by
  construction: the repository surface is `record` + `list` only — no
  update/delete/upsert (R2026-013: a log that can be edited is not a log).
  **Tamper-evident per-tenant SHA-256 chain**: every event carries
  `event_hash` (canonical payload incl. `prev_hash`) and chains
  head-to-tail; `verify_chain` recomputes and fails on any edit, deletion,
  or reorder — proven by an integration test that edits stored JSON in SQL
  and by the live E2E (chain True on an intact trail). Per-tenant `created_at`
  is strictly increasing (monotonic clock), so chain order is deterministic.
  **Store-level WORM (FAZ 016)**: migration `0002_audit_events_worm` installs
  BEFORE UPDATE/DELETE row triggers + a BEFORE TRUNCATE statement trigger on
  `audit_events` (plpgsql guard raising `SQLSTATE 55000`), so the database
  itself rejects non-INSERT writes through the normal role path. A PostgreSQL
  table owner can disable user triggers, so production must separate table
  ownership from the append role and add independent chain-head anchoring.
  Proven by `tests/test_migrations.py` + live probes.
  Reads: `GET /v1/audit/events` — **admin-only**
  (`require_any_role(admin)`), tenant-membership-scoped and tenant-filtered at
  the repository, paged, filtered, newest-first. Security-event coverage,
  retention and independent chain-head anchoring remain open.
- **DB**: async SQLAlchemy, connection pooling; secrets via env only.
- **Secrets policy**: no secrets committed; `.env` git-ignored; `.env.example`
  placeholder values flagged for rotation.
- **Data handling**: personal data graded Confidential/Restricted per
  DATA_CLASSIFICATION.md; LLM prompts carry derived evidence only — never raw
  player PII (charter §6, principle A.5).

## Baseline gaps (tracked)
1. Tenant context is now bound to authenticated `tenant_memberships` (FAZ 020),
   but every future tenant-owned data/object path must carry the same check.
2. No dependency/container scanning — FAZ 097.
3. Audit persistence is live for decision/provenance mutations with advisory-lock
   ordering, but independent anchoring, database-owner separation, security-event
   coverage and retention remain open.
4. Key rotation, secret scanning (gitleaks-style), SSRF protection for provider adapters — FAZ 005/097.
5. HS256 key rotation/managed secrets and distributed Redis throttling remain
   required before production — RISK-016.
6. LLM consumption remains feature-flagged but cost caps and alerting are still
   required before scale — RISK-017.

## Binding principles (charter §6, no exceptions)
Least privilege · deny-by-default · tenant isolation proof · audit every
mutation/inference · LLMs never compute · abstain on insufficient evidence ·
licensing compliance · personal data minimizes retention (GDPR sports posture).
