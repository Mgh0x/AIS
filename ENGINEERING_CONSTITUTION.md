# ENGINEERING CONSTITUTION (v0.2 — ratifiable at FAZ 003)

> Version 0.2, FAZ 003. Machine-checkable rules (R1–R5) are enforced by
> `backend/scripts/constitution_check.py` + ruff + mypy — the `make constitution`
> gate. The gate must exit 0 at every phase sign-off.

## A. Non-negotiable domain principles
1. **One question.** "Should Club X sign Player Y for Role Z, at this cost,
   under these constraints?" — everything else supports it.
2. **No naked averages.** Every metric ships the full context envelope
   (opponent quality, league strength, role, game state, minute reliability,
   confidence, evidence, feature importance, data quality) or it does not ship.
3. **Separate the nine realities** (observe → underlying → fit → tactics →
   squad → transferability → projection → value → risk) and never conflate them
   in a single number without disclosing composition.
4. **Never hide uncertainty.** abstention is a feature; fabrication is a defect.
5. **LLMs explain verified outputs only.** No metric, statistic, or scouting
   claim is produced by an LLM.
6. **Raw data immutable; derivations reproducible** and version-pinned.

## B. Software rules (machine-checkable — gate `make constitution`)
- **R1 Layer dependency direction.** `shared` imports nothing internal;
  `common` → `shared`; `domain` → `shared` + `domain` (+ `common.errors`,
  `common.ids` only); `application` → `domain`/`shared`/`application`;
  `features` → `shared`/`common`/`features`; `infrastructure`/`api` are top
  (import anything). Violation = gate failure.
- **R2 Persistence hygiene.** Every ORM table has `created_at` + `updated_at`
  (TimestampMixin). Tables carrying external/derived football data additionally
  have `source` + `version` (ProvenanceMixin). Documented system-table
  allowlist (timestamps only): `tenants`, `users`, `user_roles`, `audit_events`.
  Violation = gate failure.
- **R3 No TODO/FIXME/XXX markers anywhere in `src`.** Debt is tracked in
  RISK_REGISTER with IDs, not in code. Violation = gate failure.
- **R4 No bare `print()` in `src`** (structured logging / return values only).
  Violation = gate failure.
- **R5 No magic numbers in `domain/`** — report-only (W5 warnings); domain
  constants are named (UPPER_SNAKE, `PercentileAnchors`, `GameStateWeightSet`).
  Remaining warnings are tracked debt (RISK-015).
- **R6 ADR discipline.** Every decision lives in `DECISIONS/ADR-NNN-*.md`:
  unique sequential number (never reused), `# ADR-NNN:` title, Status /
  Context / Decision / Consequences sections, listed in `DECISIONS/README.md`
  index. Accepted ADRs are immutable; changes are new superseding ADRs.
  Violation = gate failure.
- **Lint**: `ruff check` clean. Baseline E,F,I,UP,B,SIM,C4 plus, since FAZ 020.1:
  S (security — a local gate, not only CodeQL in CI), DTZ (naive datetimes,
  binding under ADR-022), A (builtin shadowing), ERA (commented-out code),
  RUF, ASYNC, LOG/G, N, RET, PIE/INT/T20, TRY. Every `ignore` and
  `per-file-ignores` entry in `pyproject.toml` carries its justification inline.
- **Coverage**: branch coverage enforced in CI via `make coverage` against the
  `fail_under` floor in `pyproject.toml` (82%, real figure 83.27% at FAZ 020.1).
  The floor exists to stop erosion, not as a target to game.
- **Types**: `mypy --strict` clean (32 modules, no issues at FAZ 003).
- **Adopted (soft rules)**: Clean Architecture, DDD, repository pattern,
  dependency injection, SOLID, DRY, KISS. Module organization is not
  uniformly feature-first — see ADR-023: vertical slices for generic
  subdomains, layers for the football core domain.
- No duplicated logic; no hidden dependencies; no dead code at any gate.

## C. Quality gates (weekly + at every phase gate)
- **Correctness**: `backend/tests/unit/` (no database, must stay fast) and
  `backend/tests/integration/` (real PostgreSQL, real migration chain) for every
  feature. Regression (golden records, REQ-TEST-001) and performance suites are
  required by this constitution but **do not exist yet** — owed at FAZ 030/078.
  A feature is not "tested" because it has unit tests alone if its real risk is
  in the database or the HTTP path (see RISK-031, where fake-dependency HTTP
  tests hid two broken routers).
- **Reproducibility**: golden records replay byte-identical.
- **Data/ML**: temporal splits, point-in-time joins, calibration, subgroup checks,
  baseline comparisons, leakage tests.
- **Security**: tenancy isolation proof, RBAC, audit, secrets.
- **Truthfulness**: every claim links evidence + population + date + role + version + uncertainty.
- **Scale**: designs must survive 10M players / 500 competitions / 1000 clubs /
  50 years of data / full UEFA audit (quality gate in Master Control Prompt).

## D. Review roles (self-review checklist)
Work is reviewed as: staff engineer · data engineer · ML reviewer · football
analyst · security reviewer · product/UX reviewer. Findings are severity-ranked;
critical/high must be fixed before phase sign-off.

## E. Violation policy
- Gate failure blocks phase sign-off; the phase does not advance until exit 0.
- W5 debt is enumerated in RISK_REGISTER and paid down in dedicated debt phases.
- Any relaxation of R1–R4 requires an ADR + constitution amendment (section E
  of the amendment rule) and re-run of all gates.

## F. This constitution is amendable
Amendments recorded in `docs/audits/` + CHANGELOG with rationale and re-run of affected gates.
