# PHASE-020 Audit Reconciliation

**Review date:** 2026-08-06

**Reviewer:** GPT-5.6 independent final reviewer

## Claude Report Availability

No Claude audit report was available in the shared repository at review time.

The following checks were performed:

- `Glob docs/audits/*` returned only `docs/audits/FOUNDATION-AUDIT-001.md` before this review's output files were added.
- `Glob **/*CLAUDE*` returned no files.
- Repository-wide Markdown content search for `Claude`, `CLAUDE`, `claude`, `technical audit` and `audit report` returned no Claude report.
- Git history cannot supply the report because the repository has no commits.

Therefore no Claude finding list, severity list or conclusion can be classified without inventing evidence. The absence is recorded as a review limitation, not treated as acceptance.

## Required Classification

| Claude source/finding | Classification | Reason |
|---|---|---|
| Claude audit report | NEEDS MORE EVIDENCE | No report or finding list exists in the shared workspace; no external conclusions were supplied to reconcile |
| Claude severity labels | NEEDS MORE EVIDENCE | Severity cannot be accepted or downgraded without the underlying evidence and reproduction |
| Claude go/no-go decision | NEEDS MORE EVIDENCE | The independent decision is based on executable evidence and does not rely on an unavailable report |

There are no additional Claude findings to classify as `CONFIRMED`, `PARTIALLY CONFIRMED`, `NOT CONFIRMED`, `DUPLICATE` or `INCORRECT`.

## Available Prior Audit Material

`FOUNDATION-AUDIT-001.md` is an earlier repository audit, not identified as Claude's report. Its findings were independently checked against the current tree as follows.

| Prior finding | Classification against current tree | Independent result |
|---|---|---|
| F-001 broken decisions router | NOT CONFIRMED as a current finding | The current router imports and OpenAPI includes the decisions routes; real login/tenant audit probes reached the application. This does not prove full real-DB decision HTTP coverage. |
| F-002 missing configuration documentation rows | NOT CONFIRMED as the old finding | The five listed rows are present in `docs/CONFIGURATION.md`; new drift exists elsewhere, including `backend/.env.example` with `SC_BOGUS_KEY=1`. |
| F-003 stale architecture dual-layout text | PARTIALLY CONFIRMED | The old dual-layout wording was corrected, but `ARCHITECTURE.md` and `docs/02-database.md` remain stale for phases 017-019 and still describe the earlier migration/table state. |
| F-004 broken README quickstart | PARTIALLY CONFIRMED | Alembic and `SC_TEST_DATABASE_URL` are now documented correctly, but the documented `make` path is unavailable on Windows and the seed command fails on an already populated database. |
| F-005 guarded/not-yet-existing Makefile targets | NOT CONFIRMED as the old finding | Migration targets now exist and the worker target is an explicit no-op. The separate developer-experience issue is that GNU make is unavailable on the review host and pre-commit uses an invalid `cd` executable entry. |
| O-004 CI skips integration tests | CONFIRMED | `.github/workflows/quality-gates.yml` provides no PostgreSQL service or `SC_TEST_DATABASE_URL`; the DB-gated tests skip in the CI command shape. |
| O-005 decisions routes unwired | NOT CONFIRMED as a current finding | The router is included in `api/main.py` and appears in OpenAPI. Current authorization and tenant-binding defects are separate findings. |

## Important Issues Not Covered by the Available Prior Audit

The current independent audit identified these issues that are not resolved by the earlier foundation audit:

- Critical tenant impersonation because `X-Tenant-Id` is not bound to a user membership.
- Critical purpose-blind licensing and ignored `permitted_uses`.
- Model registry fallback before initialization and ignored requested model version.
- Competition/version mixing and repeated minutes in metric bundles.
- Unsafe identity merge evidence and incomplete dependent repointing.
- Missing database range/enumeration checks and unreferenced polymorphic provider IDs.
- PostgreSQL owner bypass of the trigger WORM control and concurrent audit-chain forks.
- Login route has no rate limit or lockout; JWT role/status revocation is absent.
- Global, mutable provenance records without durable terms history.
- No immutable raw manifest/checksum/point-in-time foundation.
- Full lint fails with 47 errors despite phase completion claims.
- Most integration tests use `create_all()` rather than the migration-built schema.
- No frontend exists, and configured CORS is dead.
- N+1, unbounded identity scans and OFFSET/search patterns do not match the stated scale.

## Findings Overstated by Existing Completion Material

These are not attributed to Claude, but they are material claims in the repository's phase/state documents that the independent review did not accept:

- `REQ-SEC-001` is proven for a tenant filter on decisions, not for authenticated user membership or all confidential data.
- `REQ-SEC-002` is not audit on every mutation/inference. Current audit coverage is decision creation and the listed provenance writes; login, authorization, reads, exports and identity operations are not covered.
- `RISK-008` is not safely closed merely because the ledger and generic gate exist. The gate lacks purpose and permitted-use enforcement and no adapter is forced through it.
- A `No new upgrade operations` result proves ORM metadata drift only; it does not prove WORM triggers, policies, permissions, data quality or lineage are present.
- A 238-pass test result is real when a PostgreSQL environment is supplied, but it is not the CI result and does not prove the normal integration suite uses the migrated schema.
- The current project state is not a single source of truth: it says phase 017 is current while phase 019 code/report exists and phase 020 is absent.

## Reconciliation Conclusion

No external Claude conclusion was available to override or soften the independent evidence. The result remains **NO-GO**. If a Claude report is supplied later, it should be reconciled against the file/line/reproduction evidence in `PHASE-020-GPT56-INDEPENDENT-AUDIT.md`; severity must not be lowered merely to permit Phase 21.
