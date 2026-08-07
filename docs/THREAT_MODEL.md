# THREAT MODEL (v0.3 — updated FAZ 014/015/016)

Method: STRIDE per component + an OWASP GenAI/LLM Top-10 crosswalk for the
explainer (sources: RESEARCH_LOG R2026-003). Risk = likelihood × impact,
graded C/H/M/L. Controls marked **[existing]** are live in the foundation;
**[planned]** map to their FAZ. Data grading in `DATA_CLASSIFICATION.md`.

## Assets / trust boundaries
- **A** external actors (scout/lead/analyst/admin) → API (JWT-authenticated)
- **B** API layer → session-bound services (per-request, tenant-scoped)
- **C** decision pipeline (rules + calibrated model + combine)
- **D** LLM explainer (network egress, evidence-only)
- **E** Postgres (decisions/evidence/provenance/audit)
- **F** object store + Parquet (raw tracking, ADR-003) — future boundary
- **G** provider adapters (ingest) — future boundary (FAZ 019/021+)

## STRIDE per component

| Threat (S/T/R/I/D/E) | Component | Risk | Mitigation [status] |
|---|---|---|---|
| S: spoof — JWT forgery / replay | B | H | HS256 pinned with `kid`; iss/aud/exp/iat/nbf/sub/jti verified (FAZ 013 TokenService); `SC_JWT_SECRET` min 32 bytes, rotated, non-default, monitored [existing] |
| S: spoof — identity cross-tenant | B→E | H | tenant context resolved per request from BC-1 header (FAZ 012); decisions tenant-scoped at data layer with `tenant_id` FK (FAZ 014); isolation proof tests (FAZ 014) [existing] |
| T: tamper — fabricated rationale/evidence | D | H | GuardedEvidenceExplainer restates records only; no free-form claims (ADR-001) [existing] |
| T: tamper — model artifact substitution | C | H | registry pins model+training version; no arbitrary artifact execution; signed artifacts FAZ 097 [existing/planned] |
| T: tamper — metric envelope at rest | E | M | provenance NOT NULL enforced at schema (ADR-007) [existing] |
| T: tamper — audit trail edited/backdated | E | M | append-only repository surface (`record`/`list` only, FAZ 015); per-tenant SHA-256 chain + `verify_chain` tamper proof — edit/deletion/reorder is provable (`tests/test_audit_repository.py`, live E2E) [existing]; **store-level WORM (FAZ 016)**: migration `0002` triggers — BEFORE UPDATE/DELETE rows + BEFORE TRUNCATE statement — raise SQLSTATE 55000 in the DB itself for every writer incl. owner (REVOKEs skipped: owner can re-grant) [existing]; chain-head signing/anchoring still [planned] (key mgmt, RISK-018 tail) |
| R: repudiation — decision without attribution | E | M | audit events written in the mutation transaction on decision.create — actor=token subject, event_hash+prev_hash chain, `verify_chain` (FAZ 015) [existing]; provenance columns + `created_by` = token subject (FAZ 014), accepted-ADR immutability [existing]; authZ/session/read events deferred — FAZ follow-up (SR-15-03) |
| I: disclosure — cross-tenant read | B→E | H | tenant-scoped repositories deny-by-default: `get`/`list` filter `tenant_id` (FAZ 014); cross-tenant read → 404/empty, proven in `tests/test_decision_tenant_isolation.py` (RISK-010) [existing] |
| I: disclosure — raw PII to LLM | D | H | template prompts carry derived evidence, never raw player PII (principle A.5) [existing] |
| I: disclosure — API over-exposure | B | M | schemas minimal; role-gated routes; OpenAPI review per route milestone [existing scaffold] |
| D: DoS — rate-limit bypass / single-node limiter | B | M | token bucket keyed on `request.client.host`, **in-memory and single-process — not distributed, not migrated to Redis** (SECURITY.md corrected 2026-08-07; a prior version of this row and of SECURITY.md incorrectly implied that migration had happened at FAZ 020). Does not parse `X-Forwarded-For`/`Forwarded`; multi-process deployment multiplies the effective limit by process count; `_hits` dict keys never evict (slow memory growth under diverse traffic). Adequate for single-instance dev/demo only. **Production gate (RISK-016, not yet built)**: Redis-backed distributed limiter + trusted-proxy header parsing + key TTL [existing limitation / planned gate] |
| D: DoS — unbounded LLM consumption | D | M | token caps, per-route limits, cost alert threshold (RISK-017) [planned FAZ 020] |
| E: elevation — admin default creds | B | H | Argon2id (OWASP m=64MiB/t=3/p=4) hashes at rest; seed admin is dev-only password, provisioning is ops (FAZ 097); role checks deny-by-default [existing] |
| E: elevation — RBAC bypass in repositories | B→E | M | canonical role hierarchy `scout<analyst<lead<admin` + `require_any_role` gates (FAZ 014); decision writes/reads flow tenant-scoped through the repository (FAZ 014); remaining services still route-only — FAZ 014 is the pattern, audit route/feature coverage with each new endpoint [existing] |

## LLM crosswalk (OWASP GenAI LLM Top 10, 2026)
| OWASP risk | SCOUT posture |
|---|---|
| Prompt injection | No tool access, no function calls; fixed template; output is record restatement |
| Sensitive info disclosure | Inputs contain derived evidence only; PII filter; no raw PII in prompts |
| Supply-chain | Registry-pinned versions; no arbitrary code/model load |
| Data poisoning / insecure output | Evidence fields validated domain invariants; JSON parsed strictly |
| Excessive agency | Explainer is stateless read-only; no agents, no tool use |
| System-prompt leakage | Prompt is a public constant — no secrets (low value) |
| RAG/vector poisoning | No RAG at FAZ 005; if adopted, isolated + provenance |
| Misinformation | Guarded template: never computes claim beyond evidence (ADR-002/004) |
| Unbounded consumption | Token cap + throttle + cost alert [planned FAZ 020] |

## DREAD-style ranking of top risks (all cited in register)
1. Cross-tenant disclosure (RISK-010) — H
2. JWT/auth maturity (RISK-016, new) — H
3. LLM PII/cost paths (RISK-017) — M
4. No CI security scanning (FAZ 097 / RISK-008 licensing gate) — M

## Enforcement hooks
- Constitution R1/R2 keep layering + provenance honest at the code level.
- Tenancy isolation proof is a **test** (FAZ 014; `test_decision_tenant_isolation.py`) — not prose.
- Secrets policy: never in code; `.env` ignored; rotation + scanner FAZ 097.
- Any conclusion here that changes a decision → new ADR (R6).