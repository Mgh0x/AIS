# FAZ 011 — Domain Map & Bounded Contexts

**Status:** COMPLETE · **Date:** 2026-08-05
**Scope (ROADMAP):** strategic design (DDD): bounded contexts, context map with
explicit relationship patterns, ubiquitous-language extension, and the rules
later phases must respect at boundaries.
**Prereqs:** FAZ 001 (charter) · FAZ 002/004 (architecture, ADRs) · **Next:** FAZ 012 (Identity, Organizations & Tenancy)

---

## 1. Objective

Make the system's *boundaries* explicit before feature phases start adding
modules: where each term is unambiguous (bounded contexts), how contexts
interact and which integration pattern each relationship follows (context map),
and which invariants every boundary must honor (no shared DB, envelope-first,
translation-at-the-edge, tenant-scoped contracts). The deliverable is the
reference document `docs/domain-map.md` plus the charter glossary extension the
charter promised ("extended in FAZ 011 Domain Map").

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-011-01 | Nine bounded contexts; core = **BC-3 Metric Intelligence & Baselines** + **BC-5 Recruitment Decision Engine**; BC-1/2/4/6/7/8/9 supporting | Differentiator lives in the contextual envelope and the auditable decision; strategic design (R2026-009) names core domains so later phases fund and protect them |
| D-011-02 | Context map patterns per pair: BC-1→all `OHS`; BC-7→BC-3 `PL`+`ACL`; BC-2→downstream `OHS`/`PL`; BC-3→BC-4/5 `PL` (metric contract); BC-8→BC-5 `C/S` (prediction contract, D7); BC-5→BC-6/9 `OHS`/`PL`; BC-6⇄BC-5 `PL` (evidence rows); BC-1..9 shared kernel; observability `SW` | Patterns are chosen, not emergent (R2026-009); each names the translation strategy and coordination level at that boundary |
| D-011-03 | `scout.shared` + `scout.common` are the **shared kernel**, kept tiny (ADR-007); typed ids/`SourceVersion`/value objects only | R2026-009: an overgrown shared kernel is a distributed monolith |
| D-011-04 | No shared database across BCs; decision record is the single append-only cross-BC artifact, owned by BC-5 | ADR-007 persistence hygiene; cross-BC reads go through published contracts only |
| D-011-05 | Verdict language owned by BC-5 only; contextual envelope owned by BC-3 only; downstream consumes contracts, never inner objects | REQ-FB-001 (envelope non-optional); prevents vocabulary leakage (ACL purpose, R2026-009) |
| D-011-06 | Deployment shape stays monorepo with modular boundaries; microservice cuts (if ever) align with BC boundaries | R2026-009: cuts align with BCs, they don't force them; one team, nine BCs |
| D-011-07 | Charter glossary extended with 12 domain-map terms (bounded context, context map, core domain, published language, ACL, shared kernel, tenant, raw lake, canonical event schema, registry record, scouting observation) | Charter §7 promised extension; ubiquitous language now unambiguous across BCs |

## 3. Implementation

- `docs/domain-map.md` — the reference document:
  - §2 nine bounded contexts with type, model owner, code home, status
    (now/partial/future — every cited path verified to exist).
  - §3 context map diagram (upstream→downstream, labeled patterns).
  - §4 relationship detail table (10 pairs with constraints).
  - §5 integrity rules derived from the map (no shared DB, envelope invariant,
    translation at boundary, verdict ownership, tenant-scoped contracts,
    immutability+point-in-time).
  - §6 code→context mapping (verifiable now) incl. future homes for BC-4/6/7.
  - §7 decisions this map makes explicit for FAZ 12/19/24–38/41–52/61–80.
- `docs/charter.md` §7 — glossary extended (D-011-07).
- `RESEARCH_LOG.md` — **R2026-009** (bounded context mapping research,
  appended *before* implementation per the log rule).
- No runtime code changes: strategic design document; existing packages are
  *mapped* to contexts, not reorganized.

## 4. Validation

- Gates: ruff clean, mypy clean (36 modules), **56 tests passed**, constitution
  `0 fail(s), 0 warn(s)`.
- Path check: all 24 `backend/src/scout/...` paths cited in domain-map.md
  verified to exist on disk; the single "missing" hit
  (`domain/players`) is the deliberately future BC-4 home (FAZ 41–52).
- Encoding check: `docs/domain-map.md`, `docs/charter.md`, `RESEARCH_LOG.md` all
  valid UTF-8, 0 replacement characters (regression against the R2026-006
  corruption fixed at FAZ 010).
- Cross-reference check: every claim maps to existing artifacts — charter
  ethics E5/E6/E7/E10, 01-architecture D1/D3/D4/D7, ADR-007/008,
  REQ-FB-001/REQ-SEC-001/REQ-DATA-001/REQ-ENG-002, R2026-007/009.

### Issues found during VALIDATE
1. Initial draft labeled BC-4 code home without the future marker — corrected
   to `**future**` so the path-check stays honest (and the validator ignores
   only explicitly-future paths).
2. `domain/players` does not exist yet — by design (BC-4 phases come later);
   the map says so explicitly instead of inventing a module.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-011-01 | BC boundaries are partly *aspirational* (BC-4/6/7 have no code yet); the map risks being read as current state | Every row carries a status column; §6 verifies what exists now and marks the rest future |
| SR-011-02 | "Nine BCs, one team, one monorepo" — context-map vocabulary may over-promise service seams | Explicitly stated in §7: modular boundaries now, microservice cuts *align* later only if needed; the map constrains contracts, not deployment topology |
| SR-011-03 | No automated check enforces BC boundary rules (e.g. no cross-BC imports) | Import-graph enforcement is a constitution-level tool; proposed as a future rule when BC-4/6/7 code lands (FAZ 41+), tracked in §7 decision list |
| SR-011-04 | Glossary now duplicates terms between charter and domain-map | charter = definitions; domain-map = relationships/ownership; cross-linked to avoid drift |
| SR-011-05 | BC-6⇄BC-5 bidirectional evidence flow is the loosest relationship in the map | Kept `PL` (contract-shaped) and explicitly tied to charter E5 (human evidence distinct from model output); enforcement lands with the case-management phases (FAZ 61+) |

## 6. Risk Impact

- No new risks. Reduces: boundary-drift risk before data/player phases
  (R2026-009 anti-patterns: shared DB, vocabulary leakage), and the
  "distributed monolith" risk if shared kernel grows (mitigated by D-011-03 +
  ADR-007).
- Gives FAZ 12/14 (tenancy isolation), FAZ 19 (provenance), FAZ 23+ (raw lake),
  FAZ 41+ (feature store/DNA) a standing contract map to implement against —
  closing the gap that those phases previously had no boundary reference.

## 7. Artifacts

- `docs/domain-map.md`, `docs/charter.md` §7 (glossary extension),
  research R2026-009.
- No code changes; package layout untouched by design (D-011-06).
