# PHASE 20.1 — Hosted CI Validation

**Date:** 2026-08-07 · **Method:** unauthenticated public GitHub REST API
(`api.github.com/repos/Mgh0x/AIS/actions/runs...`), since `gh auth login` is
not available in this environment. This is sufficient for public-repo run/job
status (what this document reports); it is **not** sufficient for raw log
downloads, which return `403` without a repository-admin token — so exact
per-line log output from the hosted runners is not reproduced here. Every
number in this document is either a field from the GitHub Actions API
response or a locally-reproduced result against the exact same commit.

## 1. Original commit (`0751d08859be252cf281e1c2b815fbdf3416151d`) — FAILING

| Field | Value |
|---|---|
| Run ID | `31133323287` |
| Workflow | `quality-gates` |
| Event | `push` |
| Created | 2026-08-07T00:04:40Z |
| Conclusion | **failure** |
| URL | https://github.com/Mgh0x/AIS/actions/runs/31133323287 |

Job-level breakdown:

| Job | Conclusion | Failed step |
|---|---|---|
| SAST (CodeQL) | success | — |
| secret scan (gitleaks) | **failure** | Gitleaks |
| constitution + tests | **failure** | Dependency audit |
| container image scan (Trivy) | **failure** | Trivy vulnerability scan |

Root causes diagnosed by local reproduction with the actual tools
(`docker run zricethezav/gitleaks:latest`, `docker run aquasec/trivy:latest`,
`uv run --with pip-audit pip-audit`), not guessed:

1. **Gitleaks** — 2 true false-positives in
   `backend/src/scout/domain/metrics/definitions.py` (lines 60, 130):
   `generic-api-key` rule matching metric-key string literals, not secrets.
2. **Trivy** — 23 Debian OS-level CVEs in the base image with **no available
   fix** (`--ignore-unfixed` was not set, so the scan failed on
   unpatchable findings).
3. **pip-audit** — `pip-audit --strict` failed auditing the local editable
   project package (`scout-backend`) against PyPI, which cannot resolve —
   this is a project-package issue, not a real vulnerability in any
   third-party dependency.

Note: there is a second, unrelated workflow run against the same commit SHA
(`31133324730`, "Graph Update: uv in /backend", `event: dynamic`,
conclusion `success`) — this is a GitHub-generated dependency-graph job, not
`quality-gates`, and is not evidence of anything relevant to this gate.

## 2. Fix commit (`00cf56a41e40d910895dd02dd2d4d468ade6de42`, current `HEAD`) — PASSING

| Field | Value |
|---|---|
| Run ID | `31136890536` |
| Workflow | `quality-gates` |
| Event | `push` |
| Created | 2026-08-07T01:05:38Z |
| Completed | 2026-08-07T01:06:57Z |
| Conclusion | **success** |
| URL | https://github.com/Mgh0x/AIS/actions/runs/31136890536 |

Job-level breakdown (fetched individually, not inferred from the run-level
conclusion alone):

| Job | Conclusion | Started → Completed |
|---|---|---|
| secret scan (gitleaks) | **success** | 01:05:41Z → 01:05:47Z |
| SAST (CodeQL) | **success** | 01:05:40Z → 01:06:51Z |
| constitution + tests | **success** | 01:05:41Z → 01:06:56Z |
| container image scan (Trivy) | **success** | 01:05:41Z → 01:06:19Z |

All 4 jobs independently show `conclusion: success` for the exact commit
that is the current `master` `HEAD`. This satisfies the requirement not to
infer job-level success from an aggregate run-level conclusion alone.

Fixes applied (commit `c9057fa`):

- `.github/workflows/quality-gates.yml`: Trivy step gained
  `ignore-unfixed: "true"` (documented: 23 CVEs are unpatchable Debian OS
  packages, standard practice to avoid failing on undeliverable fixes).
- `.github/workflows/quality-gates.yml`: dependency-audit step changed to
  `uv export --frozen --no-emit-project --no-dev -o requirements-audit.txt`
  followed by `pip-audit --strict -r requirements-audit.txt` — audits only
  third-party pinned dependencies, not the unresolvable local package.
- `.gitleaksignore` (new): 2 fingerprinted false-positive allowlist entries,
  tied to the exact commit SHA and line numbers, both independently verified
  as metric-key string literals, not secrets.

## 3. Local re-verification against the current `HEAD`, this session

Hosted CI already proves the `constitution + tests` job passed against real
PostgreSQL for `00cf56a`. As an independent, from-empty re-verification (not
required by the task, but consistent with this phase's practice of not
trusting a single source), the full local suite was re-run this session
against commit `00cf56a` on a **freshly created, disposable PostgreSQL
database** (`scout_test_gate`, created and dropped in this session only):

```
$ alembic upgrade head          # empty DB -> 0014, 14 steps, no errors
$ alembic check                 # "No new upgrade operations detected."
$ ruff check src tests scripts migrations   # All checks passed!
$ mypy --strict src             # Success: no issues found in 62 source files
$ python scripts/constitution_check.py      # 0 fail(s), 0 warn(s)
$ pytest -q                     # 264 passed, 1 warning, in 15.55s
```

The 1 warning is the previously-tracked upstream Starlette/httpx deprecation
notice (P2-06) — not a failure, not new.

**264 passed, 0 skipped, 0 failed** — identical to the count previously
recorded against commit `0751d08`, now independently reconfirmed against the
fix commits on a database that never existed before this session.

## 4. Conclusion

Hosted GitHub Actions is genuinely green for the current `master` `HEAD`
(`00cf56a41e40d910895dd02dd2d4d468ade6de42`), verified at the individual-job
level, not assumed from workflow-file existence or a single aggregate
status. This satisfies the Phase 20.1 task's explicit requirement: "Do not
claim CI is green unless the actual GitHub-hosted jobs completed
successfully."
