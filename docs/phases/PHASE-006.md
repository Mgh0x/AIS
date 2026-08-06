# PHASE-006 — Developer Experience & Toolchain

- **Date**: 2026-08-05 · **Status**: COMPLETE · **Gate**: green — ruff clean (src/tests/scripts), mypy clean (32 files), constitution_check 0/0, pytest **29 passed**
- **Scope**: canonical toolchain (`uv` on Python 3.12), first real test suite against the decision engine, pre-commit wiring, `make` polish. No external acceptance (user directive).

## 1. Inspect
- Gates (ruff/mypy/constitution_check) were validated on Python 3.14 + pip; no
  canonical env pinned the interpreter. `backend/tests/` existed but was empty —
  the decision engine (envelope, pipeline, rules scorer, calibrated GLM) had
  zero tests (RISK-004).

## 2. Research
- No new research entries required (tooling choices were already locked in FAZ 002:
  uv, pytest, ruff, mypy). Follow-up verification used installed tool versions:
  uv 0.11.26, Python 3.12.13, pre-commit 4.6.1, pytest 9.0.3.

## 3. Plan
- Make `uv` + `backend/.python-version` (3.12) canonical; regenerate the lockfile.
- Test suite (pytest, marker `integration` for DB-bound cases): envelope
  invariants, pipeline combine/verdict/gate, rules scorer math, calibrated GLM
  contract — via a `metric_factory` fixture.
- pre-commit config (local hooks: constitution gates + ruff + mypy + pytest);
  `make lint` covers scripts.

## 4. Implement
- `uv sync --extra dev` → `backend/uv.lock` (Python 3.12.13).
- Tests: `tests/conftest.py` (metric factory), `tests/test_envelope.py` (12),
  `tests/test_pipeline.py` (8), `tests/test_rules_scorer.py` (5),
  `tests/test_calibrated_model.py` (4). pytest `asyncio_mode = "auto"`.
- `.pre-commit-config.yaml` (local hooks, all four gates, `pass_filenames: false`).
- Makefile: `lint` now covers `scripts`; `test` target confirmed present.
- **Product defects fixed (tests earned their keep):**
  1. `MetricBundle.coalesced` sample-fallback computed `per90/confidence` with
     zero weights — produced an all-zero merged row that violated the
     `ci_low <= per90 <= ci_high` invariant (envelope.py). Fallback now uses
     per-row samples as weights throughout.
  2. `CalibratedLogisticModel.predict` with a feature vector not overlapping the
     coefficients produced empty `feature_importance` → crashed the
     "importance sums to 1" invariant. `predict` now rejects non-overlapping
     vectors explicitly, and importance is computed from logit-contribution
     magnitude `|coef × value|` so any signed input normalizes (calibrated_model.py).

## 5. Validate
- `uv run pytest` → 29 passed (0.1 s). `uv run ruff check src tests scripts` →
  clean. `uv run mypy` → 32 source files clean. `python backend/scripts/constitution_check.py` → 0 fail, 0 warn.
- pre-commit hooks load; full `--all-files` run deferred until the bootstrap
  commit (RISK-013 — hooks diff against HEAD; nothing committed yet by design).

## 6. Self-review (test-author + toolchain lens)
| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | M | tests only cover pure-domain paths; no DB/API integration | `integration` marker ready; FAZ 007 CI will gate, FAZ 012+ wiring exercises persistence |
| SR-002 | M | pre-commit verified only at config level (no HEAD) | re-verify immediately after initial commit (FAZ 002 approval) |
| SR-003 | L | tests use `pytest.approx` tolerances on percentiles | intentional — float interpolation; anchors math verified at exact points too |
| SR-004 | L | negative feature values exercised by tests though production builder never produces them | documented as guard: model must not silently accept unusable vectors |
| SR-005 | L | `strict=False` on `zip` in coalesced (auto-fix) | correct by construction — `wts` is derived from `rows`; kept explicit to satisfy B905 |

## 7. Artifacts / limitations / risks / rollback / prerequisites
- **Artifacts**: `backend/uv.lock`, `backend/.python-version` (3.12), 4 test modules + conftest, `.pre-commit-config.yaml`, Makefile lint tweak, envelope + calibrated_model fixes, RISK-004 closed.
- **Limitations**: no DB-bound tests yet; pre-commit full run pending first commit.
- **Risks**: RISK-014 (no CI — FAZ 007 next), RISK-013 (no initial commit — awaiting explicit approval).
- **Rollback**: revert envelope/calibrated_model edits; tests are additive.
- **Prerequisites**: FAZ 007 (CI Quality Gates) per roadmap.
