# PHASE-003 — Engineering Constitution (enforceable gates)

- **Date**: 2026-08-04 · **Status**: COMPLETE · **Gate**: green (0/0, ruff clean, mypy strict clean)
- **Scope**: Turn the v0.1 bootstrap constitution into machine-checkable,
  gated rules. No external acceptance (user directive).

## 1. Inspect
- `ENGINEERING_CONSTITUTION.md` was v0.1 prose with "enforcement FAZ 003/006/007".
- `ruff` wasn't clean (32 violations) and `mypy --strict` had never been run.
- 15 ORM tables; 3 system tables (users/user_roles/audit_events) lacked
  timestamps; data tables relied on per-file mixins.

## 2. Research
- No new data-provision research; methodology from R2026-001 carries.
- Tooling facts verified locally: ruff selects (E/F/I/UP/B/SIM/C4),
  mypy strict with `explicit_package_bases` for src layout, pyproject-driven.

## 3. Plan
- Formalize rules R1–R5; writer: `backend/scripts/constitution_check.py` (AST).
- Centralize `TimestampMixin`/`ProvenanceMixin` in `scout.common.db`; make all
  15 tables compliant (system tables allowlisted for provenance).
- Drive ruff + mypy to clean; wire `make constitution`.
- Fix any *real* bugs discovered (F821 undefined name; shadowed map).

## 4. Implement
- `constitution_check.py`: R1 layer deps (AST), R2 table hygiene, R3 markers,
  R4 bare print, R5 magic numbers (warn-only, with named-constant heuristic).
- `common/db.py`: shared mixins; `models.py` + `features/tenants/infrastructure.py`
  conform (15/15 tables). Domain constants hoisted in `envelope.py`
  (`MINUTES_PER_GAME`, `MEDIAN_QUANTILE`, `DATA_QUALITY_CONFIDENCE_CAP`).
- Fixed **32 ruff** findings incl. real bugs: `envelope.py` `source=r.source`
  (undefined `r` → strictest-row provenance); `repositories.py` late duplicate
  `_GAME_STATES`/`_STATUS` shadowing the typed maps.
- Fixed **26 mypy-strict** findings: untyped defs, `dict[str, object]` JSONB
  type args, `float(object)` coerce helper, re-export sources for
  `CombineConfig`/`DecisionId`, `builtins.list` annotation (method-shadowing
  gotcha), duplicate-shadow fix.
- pyproject: mypy `explicit_package_bases`/`namespace_packages`, `files=["src"]`;
  Makefile `constitution` = checker + ruff + mypy.

## 5. Validate (exact results)
```
python backend/scripts/constitution_check.py   → 0 fail(s), 0 warn(s)
python -m ruff check src                       → All checks passed!
python -m mypy                                 → Success: no issues found in 32 source files
import sweep of all touched modules            → OK
make constitution                              → (same three, runnable via Makefile)
```

## 6. Self-review
| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | H | `source=r.source` — stale loop var (would crash/coerce runtime) | fixed → strictest-row provenance |
| SR-002 | H | stale `_GAME_STATES`/`_STATUS` shadowed typed maps | removed |
| SR-003 | M | mypy `files` referenced nonexistent tests dir | `files=["src"]`; tests extended at FAZ 006 |
| SR-004 | M | JSONB `dict` columns untyped → `object` coercions at runtime | `dict[str, object]` + guards |
| SR-005 | M | no CI enforcement of gates yet | RISK-014 tracked, owner FAZ 007 |

## 7. Artifacts / limitations / risks / rollback / prerequisites
- **Artifacts**: `ENGINEERING_CONSTITUTION.md` v0.2 (R1–R5 + violation policy),
  `backend/scripts/constitution_check.py`, shared mixins, green ruff/mypy gates,
  `make constitution`.
- **Limitations**: gates local-only (CI at FAZ 007); W5 warn-only by design.
- **Risks**: RISK-014 (no CI), RISK-015 (W5 growth). None critical/high.
- **Rollback**: no commit exists (RISK-013); re-run gate after any revert.
- **Prerequisites**: next FAZ 004 (Architecture Decision Records) per roadmap.