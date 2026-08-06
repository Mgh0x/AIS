# PHASE-001 — Project Charter and Success Criteria

- **Date**: 2026-08-04 · **Status**: COMPLETE — blocked for FAZ 002 until independent acceptance
- **Scope**: Product boundaries, target users, decision questions, measurable outcomes,
  non-goals, ethical limits, acceptance criteria, glossary, requirement IDs.
- **Preserved**: All prior validated work (see §6.1) — nothing deleted or rewritten.

## 1. Inspect (evidence)

| Check | Result |
|-------|--------|
| Full repo inventory (recursive, files + sizes) | done — dual-layout state confirmed |
| `import fastapi, pydantic, sqlalchemy, alembic` | OK |
| `import scout.config` (src tree) | OK |
| `import scout.common.config` (backend tree) | OK |
| Full 22-module import sweep of `src/scout` | OK after self-review fixes |
| 7 canonical metric keys vs DATA_DICTIONARY | exact match |

## 2. Research (cited — full entries in RESEARCH_LOG.md)

R2026-001 (2026-08-04, web search verified): industry landscape of football
recruitment analytics (footyapps scouting-tools listing, worldmetrics 2026
analytics-services comparison, RealMetric DNA-driven platform, ScoutEngine).
**Decision affected**: success metrics SM-01..SM-10 target decision-grade
auditability and scout workflow, not feature-count parity; persona set confirmed.
License note: editorial/marketing pages only; provider data licensing is a later
phase (FAZ 019/021).

## 3. Plan → Implement (deliverables)

| Deliverable | Path | Acceptance |
|-------------|------|-----------|
| Charter (users, questions, non-goals, SM-01..10, ethics, glossary, REQ registry, AC-01..05) | `docs/charter.md` v0.1 | AC-01 |
| Repository memory bootstrap (13 files) | PROJECT_STATE, ROADMAP (100 phases), REQUIREMENTS_TRACEABILITY, ENGINEERING_CONSTITUTION v0.1, DECISIONS/ADR-001..004, RESEARCH_LOG, DATA_SOURCES, DATA_DICTIONARY, MODEL_REGISTRY, RISK_REGISTER, SECURITY v0.1, CHANGELOG, ARCHITECTURE | AC-02 |
| Real cited research | RESEARCH_LOG R2026-001 | AC-03 |
| Preservation + RISK-001 documented | PROJECT_STATE, RISK_REGISTER | AC-04 |

## 4. Validate (exact commands & results)

```
python -c "import fastapi, pydantic, sqlalchemy, alembic"                     → core deps OK
python -c "import scout.config"                                               → OK
python -c "import scout.common.config"                                        → OK
22-module import sweep (src/scout)                                            → OK (post-fix)
sorted(DEFAULT_METRIC_DEFINITIONS.keys())                                     → 7 keys, matches DATA_DICTIONARY
```

## 5. Self-review (six lenses) — findings

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | H | `domain/metrics/envelope.py` `min(genexpr, key=)` → **SyntaxError**; foundation never compiled | fixed (parenthesized list) |
| SR-002 | H | `application/ports.py` + `infrastructure/db/repositories.py` imported non-existent `scout.domain.players` | fixed → `scout.domain.clubs.entities` |
| SR-003 | M | `fisikali` typo in family comment/dictionary | fixed → `physical` |
| SR-004 | M | `backend/common/logging.py` imports `structlog` not installed in env | recorded RISK-011 (owner FAZ 002/006) |
| SR-005 | M | Seed GLM coefficients are placeholders; could be mistaken for trained | MODEL_REGISTRY honesty flag; RISK-002 |

## 6. Artifacts, limitations, risks, rollback, prerequisites

- **Artifacts**: §3 table + `docs/phases/PHASE-001.md` + memory files.
- **Limitations**: Charter is v0.1 (evolves at FAZ 003/011); no tests/CI yet
  (FAZ 006/007); monorepo not yet normalized (FAZ 002); no provider data ingested.
- **Risks**: RISK-001 (dual layout), RISK-004 (no tests), RISK-011 (structlog) open
  with owners; no new critical/high introduced.
- **Rollback**: charter/memory are documentation — reverting = git restore after
  FAZ 002 initializes the repository; no data or schema touched this phase.
- **Prerequisites for FAZ 002**: independent acceptance of this phase; then
  monorepo normalization must resolve RISK-001 and re-verify both trees.

## 7. Independent-verification handoff (per acceptance prompt)

FAZ 001 is **NOT** self-accepted. Verifier must confirm: AC-01..05 evidence above,
real cited research, absence of placeholders/fabrication, doc-code consistency,
and the exact command results listed in §4 before FAZ 002 starts. **Phase halted
pending verification.**