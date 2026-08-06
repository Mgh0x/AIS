# DATA_CLASSIFICATION (v0.1 — FAZ 005)

Classification governs handling, access and retention. Grade per asset:
**Public** (no access control) · **Internal** (any authenticated user) ·
**Confidential** (role-restricted; RBAC) · **Restricted** (least privilege,
rotation, audit — secrets, credentials). GDPR framing per UK/EU GDPR guidance
for sports (sources: RESEARCH_LOG R2026-003).

| Asset | Grade | GDPR status | Where it lives | Retention (policy) | Owner | Controls |
|-------|-------|-------------|----------------|--------------------|-------|----------|
| Player identity (name, DOB, nationality, contract end) | Confidential | Personal data (identifiable) | Postgres `players` | club/player context; min necessary | data/eng | RBAC; no export API without auth |
| Player contextual performance metrics | Confidential | Personal data when identifiable | Postgres `player_season_metrics` | same | data/eng | RBAC; provenance NOT NULL |
| Raw tracking / positional streams | Confidential | Personal data (identifiable players) | Object storage + Parquet (ADR-003) | per provider contract | data/eng | tenant isolation; provider license ledger (FAZ 019) |
| Decision records + evidence | Confidential | Personal + commercial mix | Postgres `decisions`, `decision_evidence` | audit-pinned (golden) | decision/eng | RBAC; audit_events on mutation |
| Club / competition reference data | Public→Internal | Non-personal | Postgres reference tables | indefinite | data/eng | read-only via API |
| User accounts (email, password hash, roles) | Restricted | Personal data | Postgres `users`, `user_roles` | account lifecycle | security | hashed at rest (FAZ 013); never logged |
| Audit events | Confidential | Personal data (actor) | Postgres `audit_events` (append-only intent) | 7y (audit) | security | append-only; no update path |
| Model artifacts / registry / coefficients | Confidential | Non-personal (IP) | Postgres `model_registry` + artifact store | version-pinned | ml/eng | registry pins; no arbitrary artifact exec |
| LLM prompts + outputs | Internal | May embed derived numbers — never raw PII | log/observability (no PII) | 30d ops | eng | template-only prompts; PII filter |
| API/session/IP rate-limit data | Confidential | IP = personal data | in-memory → Redis (FAZ 020) | minutes | eng | short TTL; no long-term store |
| Secrets (JWT secret, DB URLs, provider API keys) | Restricted | n/a | env/secret manager only | rotated | security | env-only; `.env` ignored; scanner (FAZ 097) |
| Research/memory docs | Internal | Mostly non-personal | repo docs/ | project lifetime | eng | repo ACL |

## Rules derived from this register (binding)
1. **Restricted** data: secrets managers + rotation only; never in logs, code,
   or committed examples (RISK-003).
2. **Confidential** data: RBAC-read, tenant-isolated, provenance-pinned,
   audited mutations. LLM pipeline may see **derived evidence only** — raw
   player PII never enters prompts (principle A.5).
3. **Public** data is the only surface allowed unauthenticated.
4. Retention: personal data kept only while the platform's purpose requires;
   audit/decision records pinned per audit policy.
5. Children's data (youth academies, future scope) gets enhanced protection
   (parental consent, stricter access) per GDPR sports guidance — flagged for
   FAZ 097 review when youth data is introduced.
6. RoPA (Record of Processing Activities) + DPIA check: required before any
   provider adapter processes personal data (FAZ 019 gate).

## Review cadence
Re-classify at every audit milestone (20/40/60/80/100) and whenever a new
provider or data type is adopted (FAZ 019/021+).