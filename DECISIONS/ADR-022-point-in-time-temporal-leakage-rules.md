# ADR-022: Point-in-time and temporal-leakage rules (design contract for FAZ 021+)

- **Status**: accepted · **Date**: 2026-08-07 · **Decision makers**: engineering
- **Relates**: Phase 20.1 closure, RISK-009 · **Supersedes**: —

## Context

RISK-009 ("point-in-time leakage in future features") has been tracked since
early phases as open, deferred to FAZ 084. That deferral is correct for
*implementing* leakage tests against real models — there is no model to test
yet. But FAZ 021's ingestion contract and FAZ 026-039's feature/metric work
need the *rule* now, or every feature built between here and FAZ 084 risks
baking in leakage that only surfaces once there is finally a model to catch
it — far more expensive to unwind than to prevent at the contract level.

Phase 20.1 does not implement temporal validation tooling (that remains
FAZ 084 scope, per the Phase 20/21 circularity resolution: Phase 20 requires
the rule to exist as a contract, not the enforcement tooling).

## Decision

1. **Every derived feature, metric, or evidence row carries an explicit
   `as_of` semantic**: the row represents what was knowable using only data
   with an effective/acquisition time at or before the row's own reference
   point (a match date, a decision's `created_at`, etc.). A row must never be
   computed using information whose real-world effective time is *after*
   the point it is being used to explain or predict.
2. **`acquired_at` (already present on `raw_manifests`, migration 0006) is
   the floor, not the ceiling.** Data cannot be used before it was actually
   acquired, regardless of what real-world date it describes — a provider's
   corrected historical dataset ingested today cannot retroactively appear
   "available" as of its historical match date for point-in-time purposes.
3. **Season/competition-edition boundaries are temporal boundaries.** A
   metric bundle or event query for "as of matchday N" must not silently
   include matchday N+1 or later data — this generalizes ADR-021's grain
   rules into a temporal dimension: grain identity prevents *scope* mixing,
   this rule prevents *time* mixing.
4. **Any future training/evaluation split (FAZ 084+) must partition by
   real-world time, not by row-insertion time or random shuffling** — the
   two are not equivalent once backfills or corrected re-ingestion (ADR-021
   rule 2) exist in the data.
5. **Decisions are immutable snapshots.** A `Decision` row's evidence must
   reflect only what was knowable as of `decision.created_at`; a decision is
   never silently recomputed as new data arrives — a new evaluation is a new
   `Decision` row, matching the existing "raw data immutable, derivations
   reproducible" constitutional principle.

## Consequences

(+) Every phase between now and FAZ 084 has an explicit rule to build
    against, rather than discovering leakage only once temporal validation
    tooling finally exists to catch it.
(+) Rule 5 is already consistent with current `Decision`/`DecisionEvidence`
    behavior (append-only, versioned) — this ADR names the invariant
    explicitly rather than leaving it implicit.
(-) No enforcement tooling exists yet (FAZ 084 scope) — this ADR is a
    contract engineers must follow by discipline until automated leakage
    tests exist, the same way R1-R7's machine-checkable constitution rules
    did not always exist either. Tracked as RISK-009, unchanged severity.
(-) Rule 4's "real-world time" partitioning has no implementation yet since
    no training pipeline exists (MODEL_REGISTRY.md's only entry is an
    untrained placeholder) — this rule binds the *eventual* pipeline, not
    anything running today.

## Alternatives rejected

- **Deferring this rule entirely to FAZ 084 alongside the tooling**:
  rejected because FAZ 021-039 will make dozens of ingestion and
  feature-engineering decisions before FAZ 084 arrives; without a stated
  rule now, "point-in-time correct" would be reinvented ad hoc, inconsistently,
  per phase.
- **A single global `effective_date` column added retroactively to every
  table**: rejected as premature schema churn — the existing `acquired_at`
  (raw_manifests) and `created_at` (everything else) already carry enough
  information to express these rules without a new column; a dedicated
  point-in-time query layer is appropriately FAZ 084+ implementation work.
