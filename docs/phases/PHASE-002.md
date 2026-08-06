# PHASE-002 — Repository and Monorepo Foundation

- **Date**: 2026-08-04 · **Status**: COMPLETE · **Gate**: continues (user directive: no external acceptance)
- **Scope**: Normalize monorepo (backend canonical), deterministic local setup, resolve RISK-001.
- **Research**: R2026-001 carries over (no new data-provision research needed for a layout phase);
  no new browsing warranted. Recorded honestly.

## 1. Inspect
- Full before/after tree captured in PROJECT_STATE. Two layouts pre-merge:
  decision foundation in `src/scout`, monorepo scaffold in `backend/src/scout` (RISK-001).
- Makefile already referenced `backend/` (uv, `scout.api.main:app`, alembic, celery) →
  confirmed `backend/` canonical direction.

## 2. Plan
- Move decision foundation into `backend/src/scout`; delete root `src/` + root `pyproject.toml`.
- Merge config into `scout/common/config.py` (single Settings, `SC_` prefix,
  `sync_database_url()` for tenant layer).
- Update 4 `scout.config` importers → `scout.common.config`.
- Merge backend `pyproject.toml` (decision deps + dev tools; optional-dependencies for pip).
- Create minimal `scout/api/main.py` (health; Dockerfile/Makefile doorway).
- Clean dead/broken code found in inherited deps.py.
- Install dev deps (closes RISK-011). `git init`.

## 3. Implement
Files touched: `backend/src/scout/common/config.py` (rewritten), `backend/pyproject.toml`
(merged), `backend/src/scout/api/main.py` (new), `backend/src/scout/api/deps.py` (cleaned:
removed broken `_latest_model`/`model_from_registry`/dead `RequestScopeSession`/unused imports),
`.env.example` (full SC_ set), `Makefile` (seed target fix), `README.md` (monorepo layout),
memory (PROJECT_STATE/CHANGELOG/RISK_REGISTER/ROADMAP).

## 4. Validate (exact commands & results)
```
pip install -e "C:\Projects\SCOUT\backend[dev]"          → success
merged-tree import sweep (32 modules)                     → OK
git init                                                 → Initialized empty Git repository
Makefile seed target now: scout.infrastructure.db.seed    → OK
```

## 5. Self-review (staff engineer + data engineer lenses)
| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | H | dead/broken asyncio helper + unused imports in deps.py | removed |
| SR-002 | M | root pyproject duplicated backend config → divergence risk | removed |
| SR-003 | M | Makefile referenced non-existent `scout.workers.cli` | fixed → `scout.infrastructure.db.seed` |
| SR-004 | M | Dockerfile CMD pointed at nonexistent `scout.api.main:app` | satisfied (main.py created) |
| SR-005 | M | sync(tenants) vs async(engine) session duality | documented; unify at FAZ 012 |

## 6. Artifacts / limitations / risks / rollback / prerequisites
- **Artifacts**: monorepo layout in PROJECT_STATE; merged config; runnable health app;
  merged pyproject; git initialized.
- **Limitations**: no commits (pending user approval); async/sync duality open (FAZ 012);
  no tests/CI/migrations yet.
- **Risks**: RISK-004 (tests), RISK-013 (no commit). Both open with owners. None new critical/high.
- **Rollback**: move `backend/src/scout/{shared,domain,application,infrastructure}` back to
  root `src/scout` + restore root pyproject; however **no git commit exists to roll back to** —
  which is precisely RISK-013.
- **Prerequisites**: explicit approval to create the initial commit (recommended next);
  then FAZ 003.