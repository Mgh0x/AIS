# PHASE-004 — Architecture Decision Records

- **Date**: 2026-08-04 · **Status**: COMPLETE · **Gate**: green (R6 ADR check, ruff, mypy)
- **Scope**: Turn the bootstrap ADR container into an enforced, machine-checkable
  decision discipline. No external acceptance (user directive).

## 1. Inspect
- Single combined file `DECISIONS/ADR-001-hybrid-decision-engine.md` hosting
  ADR-001..004 in prose form (bootstrap style) — no index, no lifecycle, no
  per-file granularity.
- Constitution had no ADR rule; the ADR practice was invisible to gates.

## 2. Research (R2026-002)
- Nygard four-section format is the right default for teams <15 engineers;
  MADR 4.0 adds front matter (decision makers, consulted) worth adopting as an
  optional extension; lifecycle Proposed → Accepted → Deprecated/Superseded;
  accepted ADRs immutable by convention; numbers sequential, never reused;
  one file per ADR + maintained index; storage in repo beats wiki
  (sources: Nygard 2011, MADR spec, adr-tools, catio/hidekazu guides 2026).

## 3. Plan
- Adopt Nygard + optional MADR front matter; document discipline + template in
  `DECISIONS/README.md`; split bootstrap ADRs into individual files; record the
  FAZ 002/003 decisions as ADR-005..008; add R6 (ADR discipline) to the
  constitution checker so the practice is gate-enforced.

## 4. Implement
- `DECISIONS/README.md`: discipline, lifecycle, template, index, citations.
- ADR-001..004 as individual files (bootstrap content, Nygard sections).
- ADR-005 canonical monorepo root; ADR-006 enforceable gates; ADR-007
  persistence hygiene; ADR-008 sync/async sessions (unify FAZ 012).
- `constitution_check.py` R6: unique sequential numbers, required sections
  (Status/Context/Decision/Consequences), README-index membership.
- Research logged as R2026-002 before implementation.

## 5. Validate (exact results)
```
constitution_check.py (incl. R6)  → 0 fail(s), 0 warn(s)
ruff check src scripts            → All checks passed!
mypy --strict                     → Success: no issues found in 32 source files
8 ADR files 001-008 present; index lists all 8
```

## 6. Self-review
| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | H | R6 heading regex anchored `$` without MULTILINE → false negatives | fixed (start-anchored, no `$`) |
| SR-002 | M | README index uses `\| 001 \|`; checker required `ADR-001` | both forms accepted |
| SR-003 | M | ADR files use `- **Status**` bullet (bootstrap legacy) vs `## Status` heading | both accepted; template documents heading form for new ADRs |
| SR-004 | L | REPO_ROOT parents[1] off-by-one → checker looked in `backend/DECISIONS` | fixed (parents[2]); verified against real path |
| SR-005 | M | ADR-001 file clobbered by filename collision during split | restored from authored content; files verified 001-008 |

## 7. Artifacts / limitations / risks / rollback / prerequisites
- **Artifacts**: `DECISIONS/README.md` (discipline+index), ADR-001..008
  (one file each), R6 gate, RESEARCH_LOG R2026-002.
- **Limitations**: no ADR tooling CLI (adr-tools not installed — not needed at
  this scale); index maintenance is convention + R6.
- **Risks**: none new. RISK-013 (no commit) still open; RISK-004 (no tests).
- **Rollback**: no commit exists (RISK-013); files are content-level, re-creatable.
- **Prerequisites**: FAZ 005 (Threat Model & Data Classification) per roadmap.