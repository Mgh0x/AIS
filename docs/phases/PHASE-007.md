# PHASE-007 — CI Quality Gates

- **Date**: 2026-08-05 · **Status**: COMPLETE · **Gate**: green — actionlint clean on workflow; full CI command sequence emulated locally (uv sync --frozen, constitution 0/0, ruff clean, mypy clean, 29 tests passed)
- **Scope**: make constitution gates + test suite machine-enforced on every push/PR (RISK-014 mitigation). No external acceptance (user directive).

## 1. Inspect
- No `.github/workflows/` existed; no git remote; branch `master` has **no
  commits** (RISK-013 — initial commit still awaits explicit user approval).
- Gates (constitution_check R1–R6 + ruff + mypy) and `make test` were local-only;
  `make constitution` invoked the checker via bare `python` (not the canonical
  uv env).

## 2. Research (R2026-004)
- Official uv GitHub-integration guide: `actions/checkout@v7` +
  SHA-pinned `astral-sh/setup-uv` (docs pin `08807647…` = v8.1.0); uv honors the
  project's pinned `.python-version` automatically; `uv sync --frozen` enforces
  the checked-in lockfile (no silent re-resolution in CI); `enable-cache`
  persists uv caches. SHA-pinning third-party actions is the supply-chain-aware
  reference pattern.

## 3. Plan
- `.github/workflows/quality-gates.yml`: single `gates` job on ubuntu-latest —
  checkout → SHA-pinned setup-uv → `uv sync --extra dev --frozen` (backend) →
  `make constitution` → `make test`. Triggers: push (master/main), PR,
  workflow_dispatch. Least privilege (`contents: read`), concurrency
  cancel-in-progress.
- Makefile `constitution` target now runs the checker through the canonical env
  (`cd backend && uv run python scripts/constitution_check.py`).

## 4. Implement
- `.github/workflows/quality-gates.yml` (as planned; header documents the
  branch-protection follow-up: mark `quality-gates` as a required status check).
- Makefile: constitution target re-pointed to uv.
- RESEARCH_LOG R2026-004 appended (pre-implementation, as mandated).

## 5. Validate
- `actionlint` (v1.7.7): "no problems found" on the workflow.
- YAML parses (jobs/steps present; `on:` is a GitHub-specific key, PyYAML reads
  it as boolean — expected).
- Exact CI command sequence emulated locally: `uv sync --extra dev --frozen` OK;
  checker 0 fail / 0 warn; ruff clean; mypy clean (32 files); pytest 29 passed.
- Docker/actionlint runtime absent on this host → used the standalone actionlint
  binary (downloaded, checksum-via-release, read-only).

## 6. Self-review (CI + supply-chain lens)
| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| SR-001 | M | required status check is a GitHub *settings* action — the workflow alone cannot enforce merges | documented in workflow header; README/PROJECT_STATE note; user must enable after first push |
| SR-002 | M | workflow untested against a live GitHub run (no remote, no commits — RISK-013) | full local emulation of every step; actionlint clean; re-verify on first real push |
| SR-003 | L | `actions/checkout@v7` uses a moving tag, only setup-uv is SHA-pinned | checkout is first-party GitHub; pin-to-SHA for both when repo goes production (noted) |
| SR-004 | L | make(1) assumed on the runner | ubuntu-latest ships GNU make; both targets also invocable without make |
| SR-005 | L | no CI security scanning (SAST/deps) yet | out of scope — tracked in docs/THREAT_MODEL (FAZ 097); dependabot/scanning later milestone |

## 7. Artifacts / limitations / risks / rollback / prerequisites
- **Artifacts**: `.github/workflows/quality-gates.yml`, Makefile constitution
  tweak, RESEARCH_LOG R2026-004, RISK-014 closed.
- **Limitations**: enforcement completes only when the repo is on GitHub with
  the required check enabled; pre-commit full run and CI live run both await the
  initial commit (RISK-013).
- **Risks**: RISK-013 (no commit — needs explicit user approval) is now the
  single item blocking rollback-safety and live CI; RISK-012 (recurrence-proof)
  fully covered once CI runs.
- **Rollback**: delete the workflow file; revert Makefile target.
- **Prerequisites**: FAZ 008 (Local Infrastructure — PG, Redis, object storage, MLflow, observability) per roadmap.
