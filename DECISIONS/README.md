# DECISIONS — Architecture Decision Records (index + discipline)

**Standard (FAZ 004)**: Nygard format, one file per ADR, stored in `DECISIONS/`,
indexed here. Lifecycle below. Accepted ADRs are **immutable by convention**;
a changed conclusion is captured in a new *superseding* ADR (the old one is
never edited after acceptance — it keeps its number).

Basis: M. Nygard, "Documenting Architecture Decisions" (2011)
(thinkrelevance.com/blog/2011/11/15/documenting-architecture-decisions);
MADR 4.0 for optional front matter / considered-options
(adr.github.io/madr); adr-tools for file/numbering conventions
(github.com/npryce/adr-tools). Research: RESEARCH_LOG R2026-002.

## Lifecycle
```
Proposed  →  Accepted  →  (Deprecated | Superseded by ADR-NNN)
                 └── never edited after acceptance
```
Numbers are sequential and never reused (deprecated ADRs keep their slots).

## Template (Nygard)
```
# ADR-NNN: <short noun phrase>
- Status: Proposed | Accepted | Superseded by ADR-NNN · Date: YYYY-MM-DD
  · Decision makers: <who> · Relates: <REQs / phases / risks>
## Context
<tensions/constraints; neutral language>
## Decision
<active voice: "We will ...">
## Consequences
(+) <positive>  (-) <negative>  (~) <neutral>
## Alternatives rejected
<name + why>
```

## Index

| # | Title | Status | Date |
|---|-------|--------|------|
| 001 | Hybrid decision engine (rules + calibrated model + guarded LLM) | accepted | 2026-08-04 |
| 002 | Contextual metric envelope as a hard invariant | accepted | 2026-08-04 |
| 003 | Tracking data never lives in PostgreSQL | accepted (impl. later) | 2026-08-04 |
| 004 | Two-source agreement drives confidence | accepted | 2026-08-04 |
| 005 | Single canonical monorepo package root (`backend/src/scout`) | accepted | 2026-08-04 |
| 006 | Enforceable engineering-constitution gates | accepted | 2026-08-04 |
| 007 | Persistence hygiene: timestamps everywhere, provenance for data tables | accepted | 2026-08-04 |
| 008 | Sync (tenant) and async (engine) sessions coexist; unify at FAZ 012 | superseded by ADR-012 | 2026-08-04 |
| 012 | Single async session machinery — tenancy folds into the async stack | accepted | 2026-08-05 |
| 013 | Football reference data model — FIFA hierarchy (CONMEBOL → CA Brasil) + ISO 3166-1 alpha-3 countries + positions (line/side) + provider-id bridges | accepted | 2026-08-06 |
| 018 | Player identity resolution — namespace-scoped provider bridges, deterministic no-auto-merge guard, Fellegi-Sunter-derived weighted scoring (v1) | accepted | 2026-08-06 |
| 019 | Data provenance and licensing ledger — automated compliance gate (provider verification, dataset validation, attibution, recording permissions) | accepted | 2026-08-06 |
| 020 | Financial decision context is informational, not a scoring input | accepted | 2026-08-07 |
| 021 | Canonical event/appearance grain (design contract for FAZ 021+) | accepted | 2026-08-07 |
| 022 | Point-in-time and temporal-leakage rules (design contract for FAZ 021+) | accepted | 2026-08-07 |
| 023 | Module organization — vertical slices for generic subdomains, layers for the core domain | accepted | 2026-08-07 |