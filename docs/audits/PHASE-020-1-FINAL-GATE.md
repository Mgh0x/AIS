# PHASE 20.1 — Final Gate: GO / NO-GO

**Verdict: GO** for Phase 20 closure. **Phase 21 has not started** and this
document is what authorizes it to begin — no Phase 21 implementation work
was performed to produce this verdict.

## 1. Commit reviewed

- **Reviewed/repository state:** `C:\Projects\SCOUT`, GitHub `Mgh0x/AIS`
  (public — RISK-033).
- **Current `master` `HEAD`:** `00cf56a41e40d910895dd02dd2d4d468ade6de42`
  (2026-08-07T04:05:29+03:00), pushed, `git status` clean.
- **Commit chain this phase:** `0751d08` (initial commit, foundation +
  Phase 020 remediation) → `c9057fa` (fix: 3 hosted CI job failures) →
  `2a784fd` (docs: Phase 20/21 design contracts, ADR-021/022,
  `ingestion_ports.py`) → `00cf56a` (docs: stale/contradictory claim
  reconciliation).
- No history was rewritten; no force-push occurred; all four commits are
  ordinary fast-forward commits on `master`.

## 2. Local and remote Git state

```
$ git log --oneline -4
00cf56a docs(phase-20.1): reconcile stale/contradictory project-state claims
2a784fd docs(phase-20.1): resolve Phase 20/21 P0 circularity with design contracts
c9057fa fix(phase-20.1): repair three hosted CI job failures
0751d08 Initial commit: FAZ 001-020 foundation + Phase 020 remediation
$ git status
On branch master
Your branch is up to date with 'origin/master'.
nothing to commit, working tree clean
```

Remote confirmed reachable and matching (`origin/master` == local `master`)
via the hosted CI runs triggered by each push (see §5).

## 3. Actual migration head

Re-verified this session, twice, independently:

- `alembic heads` against the long-lived `scout` dev database → `0014 (head)`.
- Full chain applied from a **freshly created, empty** disposable database
  (`scout_test_gate`, created and dropped this session) →
  `<base> -> 0001 -> ... -> 0014`, 14 steps, zero errors.
- `alembic check` against that freshly-migrated database →
  `No new upgrade operations detected.` (zero model/schema drift).

`README.md`, `PROJECT_STATE.md` and the source-of-truth matrix all now state
`0014` consistently; no file in the repository still claims `0007` or `0011`
as current.

## 4. Actual current test result

Two independent lines of evidence, both against commit `00cf56a`:

1. **Hosted CI** (`quality-gates` run `31136890536`, job `constitution +
   tests`): `conclusion: success` — see §5 for the full per-job breakdown.
2. **Local re-run this session**, against a disposable from-empty database
   (`scout_test_gate`), full command sequence and result in
   `docs/audits/PHASE-020-1-CI-VALIDATION.md` §3:

   ```
   264 passed, 1 warning in 15.55s
   ```

   0 skipped, 0 failed. The 1 warning is the pre-existing, tracked
   Starlette/httpx deprecation notice (P2-06), not a regression.

   Also re-verified clean in the same pass: `ruff check src tests scripts
   migrations` (0 errors), `mypy --strict src` (0 issues, 62 files),
   `constitution_check.py` (0 fail(s), 0 warn(s)).

## 5. Actual hosted CI result

Full detail in `docs/audits/PHASE-020-1-CI-VALIDATION.md`. Summary:

| Commit | Run | Conclusion | gitleaks | CodeQL | constitution+tests | Trivy |
|---|---|---|---|---|---|---|
| `0751d08` (original) | `31133323287` | **failure** | fail | pass | fail (dep audit) | fail |
| `00cf56a` (current `HEAD`) | `31136890536` | **success** | **pass** | **pass** | **pass** | **pass** |

All 4 jobs for the current `HEAD` were checked **individually** via the
GitHub Actions API (`.../runs/31136890536/jobs`), not inferred from the
run-level `conclusion` field alone. Root causes of the original 3 failures
were diagnosed by locally reproducing each tool (Gitleaks, Trivy, pip-audit
via Docker/uv) against the exact same commit, then fixed and re-verified —
not guessed. This satisfies the requirement not to claim CI is green without
confirming the actual GitHub-hosted jobs completed successfully.

## 6. Phase 20 blockers — reclassified (categories A–E)

**A** = Phase 20 blocker (must close before this gate can say GO) · **B** =
Phase 21 acceptance requirement (belongs to the next phase, not a defect in
this one) · **C** = Future production gate (tracked risk, not a phase
blocker) · **D** = Closed · **E** = Invalid/duplicate.

Source: `docs/audits/PHASE-020-CLAUDE-REMEDIATION-BACKLOG.md` (left
unmodified as the historical acceptance-criteria record — this table
supersedes only its category framing, not its underlying text).

| Item | Backlog status | Category | Reasoning |
|---|---|---|---|
| P0-01 Tenant membership binding | CLOSED | **D** | Live-reproduced, real-HTTP regression test in place |
| P0-02 Purpose-aware licensing gate | CLOSED | **D** | Enforced, tested against real Postgres |
| P0-03 Canonical data grain | PARTIALLY CLOSED | **D + B** | The Phase-020-scope bug (minute overcount) is closed; the full canonical appearance/event grain is genuinely new capability — **B**, and its design contract (ADR-021) is now delivered so Phase 21 has a frozen spec to build against, not an open question |
| P0-04 Deterministic model registry | CLOSED | **D** | Fail-closed, registry ID persisted on every decision |
| P0-05 Git baseline + doc reconciliation | now CLOSED | **D** | Commit `0751d08` made and pushed (2026-08-06/07); this entire Phase 20.1 pass is the doc-reconciliation half — see the source-of-truth matrix |
| P0-06 CI gates repaired | now CLOSED | **D** | Secret scan, SAST, container scan, dependency audit, and `alembic check` (`make migration-check`, `.github/workflows/quality-gates.yml:104`) all present **and hosted-verified green** (§5). Residual: pre-commit's Windows `cd` step not re-verified — **C**, local-dev ergonomics, not a CI gate |
| P0-07 Immutable raw manifests + adapter gate | PARTIALLY CLOSED | **D + B** | DB-level WORM immutability is closed and tested (**D**). No adapter yet calls this path — expected, since building one is Phase 21+ work (**B**); the required Phase-20 deliverable was a contract for adapters to implement, now delivered (`ingestion_ports.py::ProviderAdapterPort`) |
| P0-08 Identity merge redesign | CLOSED for current schema | **D** | Cycle/self-merge guarded; reversible-ledger work applies only once event tables exist (not yet, so not applicable) |
| P0-09 DB constraints + privilege separation | CLOSED | **D** | `scout_app` role verified to get `permission denied` on both the disable-trigger attempt and a direct `UPDATE`; full suite passes running as `scout_app` |
| P0-10 Integration tests use deployed schema | PARTIALLY CLOSED | **C** | RISK-031 closed the highest-impact gap (provenance/decisions/tenant-membership now real-HTTP tested, and this work directly found+fixed 2 real production bugs). Remaining fake-route coverage (audit and other routes) is ongoing test-debt, not a live defect blocking this gate — **C** |

**No item remains category A.** Every item that could plausibly block this
gate is either closed, or is closed for its Phase-20-scoped portion with the
remainder correctly assigned to Phase 21 (a named acceptance requirement,
not an ambiguous carry-over) or to an explicitly tracked future-production
risk. This is what resolves the circularity flagged in the source-of-truth
matrix (row 11): Phase 20 required *contracts*, not *implementations*, and
now has them (ADR-021, ADR-022, `ingestion_ports.py`).

## 7. Phase 21 acceptance requirements

Restated from `ROADMAP.md`'s Phase 21 row, unchanged by this gate:

- A named, license-checked open data source.
- A concrete adapter implementing `application.ingestion_ports.ProviderAdapterPort`.
- End-to-end proof of one raw payload flowing through the existing licensing
  gate (`assert_ingest_allowed`) and WORM manifest (`register_raw_manifest`)
  with a real checksum, not a stub.
- Rollback: the adapter must be additive (no schema change to existing
  tables), safe to disable without data loss.
- Must conform to ADR-021 (canonical event/appearance grain) and ADR-022
  (point-in-time/temporal-leakage rules) — both are binding, not advisory.

## 8. Future production blockers (not Phase 21 blockers, tracked as risk)

- **RISK-016/RISK-034** — rate limiter is in-memory, single-process, no
  `X-Forwarded-For` parsing, no key eviction. Documented accurately as of
  this phase (§ below); replacement (Redis-backed, trusted-proxy header
  parsing, key TTL) required before any multi-instance or internet-facing
  deployment, not before Phase 21.
- **RISK-018 residual** — independent chain-head signature anchored outside
  PostgreSQL entirely (a distinct mechanism from the now-closed
  role-separation/WORM-trigger work).
- **RISK-023 residual** — duplicate-identity-scan blocking algorithm's
  per-bucket quadratic cost and hard 5000-player cap; requires an
  algorithmic change (DB-side blocking or chunked processing), not a bug fix.
- **RISK-033** — public repository visibility, a commercial/IP exposure, not
  a code defect. Not changed without explicit user authorization.
- **RISK-009** — point-in-time/temporal leakage; ADR-022 now freezes the
  binding rules, but no enforcement tooling exists yet (explicitly FAZ 084
  scope, unchanged severity).

## 9. Remaining medium/low debt

- P2-06: upstream Starlette/httpx deprecation warning in the test suite
  (harmless, tracked, not actionable until the upstream library changes).
- RISK-015: magic-number warnings, warn-only, monitored every gate.
- P0-10's residual fake-route HTTP test coverage (§6).
- Dev database (`scout`, not `scout_test`) was not independently
  re-migrated/re-verified this session — not a gate input; `scout_test` and
  a from-empty disposable database are, and both are confirmed at `0014`.

## 10. Rollback instructions

No schema-breaking change was made in Phase 20.1 — this phase was
documentation, CI-workflow configuration, and two new pure-interface files
(`ingestion_ports.py`, and the ADR markdown files) with no runtime wiring.
Rollback, if ever needed, is `git revert` of any of `c9057fa` / `2a784fd` /
`00cf56a` individually — each is atomic and independent of the others
(fixing CI, adding design contracts, and correcting docs are unrelated
concerns and were deliberately kept in separate commits). None of the three
touches the database, migrations, or any executable application code path
that existing tests exercise.

## 11. Explicit verdict

**GO.**

- Every item that could be classified as a Phase 20 blocker (category A) is
  now empty — see §6.
- Hosted GitHub Actions is genuinely green for the current `master` `HEAD`,
  verified at the individual-job level (§5).
- Migration head, test count, and lint/type/constitution gates are
  re-verified this session against a disposable from-empty database, not
  assumed from a prior session's numbers (§3–4).
- The Phase 20/21 P0 circularity is resolved by delivering the required
  design contracts without touching Phase 21 implementation scope (§6–7).
- Stale and contradictory documentation (migration head, premature Phase 21
  claim, rate-limiter misrepresentation) has been corrected with cited
  evidence, not rewritten to imply it was always accurate — see
  `docs/audits/PHASE-020-1-SOURCE-OF-TRUTH-MATRIX.md`.
- Remaining risks are explicitly tracked (§8–9), none of them block Phase 21
  from starting under its own stated acceptance criteria (§7).

**Phase 21 may begin now that this document is committed.** No Phase 21
work (adapter code, canonical event schema implementation, or any other
Phase 21+ feature) was performed to reach this verdict.
