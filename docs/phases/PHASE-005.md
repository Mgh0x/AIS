# PHASE-005 — Threat Model & Data Classification

- **Date**: 2026-08-04 · **Status**: COMPLETE · **Gate**: green (ruff/mypy/checker unaffected — docs-only)
- **Scope**: classify every data asset; STRIDE + LLM threat model; map controls; fold into SECURITY posture. No external acceptance (user directive).

## 1. Inspect
- Foundation security facts: JWT HS256 + RBAC claims, in-memory rate limiter,
  secrets in env, tenant scaffold unused, audit schema exist but no persistence
  on mutations, no scanning. `SECURITY.md` v0.1 tracked these as gaps.

## 2. Research (R2026-003)
- Player performance/tracking data is **personal data** under GDPR when players
  are identifiable; athlete data is among the most sensitive categories in
  sport; youth data demands enhanced protection + parental consent; RoPA/DPIA
  discipline applies; analytics providers need processor agreements.
- STRIDE remains the component-level standard (Microsoft SDL) and combines with
  DREAD for LLM apps; OWASP GenAI LLM Top 10 2026 is the GenAI reference
  (prompt injection, sensitive disclosure, supply chain, excessive agency,
  unbounded consumption).

## 3. Plan
- `DATA_CLASSIFICATION.md`: asset × grade (Public/Internal/Confidential/
  Restricted) × GDPR × location × retention × controls; binding rules.
- `docs/THREAT_MODEL.md`: STRIDE per component with [existing]/[planned]
  controls + OWASP crosswalk + DREAD ranking.
- `SECURITY.md` v0.2; RISK-016 (auth maturity), RISK-017 (LLM cost).

## 4. Implement
- Files: `DATA_CLASSIFICATION.md`, `docs/THREAT_MODEL.md`, `SECURITY.md` v0.2.
- Register: RISK-016 (HS256/limiter/admin-hash → FAZ 013/020), RISK-017
  (unbounded LLM cost → FAZ 020).
- No production code changed (classification/threats are pre-code normative).

## 5. Validate
- Register integrity: all FAZ 005 risks reference owning phases; DATA_CLASSIFICATION
  rules trace to controls in THREAT_MODEL; gate commands re-run → still green.

## 6. Self-review (security reviewer lens)
| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | H | "public reference data" unauthenticated surface is optimistic — club/competition data may be internal | graded Public→Internal |
| SR-002 | M | GDPR posture is advisory not legal advice | license note + FAZ 097 compliance review hook |
| SR-003 | M | audit repo not yet append-only-enforced in code | noted in SECURITY gaps; enforcement FAZ 015 |
| SR-004 | M | rate limiter single-node could be bypassed with N instances | RISK-016/017 → FAZ 020 distributed |
| SR-005 | L | children's-data rule referenced to future scope | flagged for FAZ 097 when youth data adopted |

## 7. Artifacts / limitations / risks / rollback / prerequisites
- **Artifacts**: DATA_CLASSIFICATION.md, docs/THREAT_MODEL.md, SECURITY.md v0.2,
  RISK-016/017, RESEARCH_LOG R2026-003.
- **Limitations**: no legal review; controls mostly [planned] until FAZ 013/014/020;
  object-store boundary (F) is future-facing (ADR-003).
- **Risks**: RISK-016 (H), RISK-010 (future C) — owned phases set.
- **Rollback**: docs-only; no code to revert; registers re-editable.
- **Prerequisites**: FAZ 006 (Developer Experience & Toolchain) per roadmap.