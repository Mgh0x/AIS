# ADR-020: Financial decision context is informational, not a scoring input

- **Status**: accepted · **Date**: 2026-08-07 · **Decision makers**: product owner (user), engineering
- **Relates**: FAZ 020, RISK-026, migration 0007 · **Supersedes**: —

## Context

Migration 0007 (FAZ 020 remediation of H-011) added `transfer_fee_minor`,
`wage_weekly_minor`, `budget_limit_minor` and `constraint_version` to the
decision request, domain `DecisionContext`, the `decisions` table, and
`DecisionResponse`. A database `CHECK` constraint
(`ck_decision_fee_within_budget`) already rejects any request where
`transfer_fee_minor > budget_limit_minor` before it can be persisted.

Two independent audits (an external reviewer and this project's own FAZ 020
review) flagged that `DecisionService.create()` never reads these fields when
computing `rules_component`, `model_component`, or the final verdict — a deal
that clears the hard budget check but consumes, say, 99% of the budget scores
identically to one that costs almost nothing. Both audits recorded this as an
open risk (RISK-026) without resolving whether that is a bug or a deliberate
scope boundary, because the correct behavior is a product decision — an
arbitrary threshold or weighting invented by an engineer without that
decision would itself have been a defect (fabricated policy dressed as a
fix), which is exactly the failure mode this project's own constitution (§A2,
"no naked averages"; §A4, "abstention is a feature, fabrication is a defect")
warns against.

## Decision

For FAZ 020, financial context is **informational only**. It is captured,
persisted, DB-validated for internal consistency (`fee <= budget`), and
returned in full on every `DecisionResponse` — but it does not affect
`rules_component`, `model_component`, `confidence`, or the `verdict`. A club
can see the financial terms attached to a recommendation and apply its own
judgment; the sporting recommendation and the financial feasibility are
reported as two separate, honestly-labeled facts rather than blended into one
number without disclosing the blend (the same "nine realities, never
conflated" principle already applied to on-pitch metrics extends here).

A future phase may introduce an explicit, weighted financial-fit component
(budget-consumption ratio, wage-to-budget sustainability, contract-length
risk) as a genuine scoring-methodology change — that requires its own ADR,
its own calibration/backtest evidence, and is out of scope for this decision.

## Consequences

(+) No fabricated scoring weights or thresholds were invented without a
    product decision behind them.
(+) The financial-context ambiguity both audits flagged is resolved — RISK-026
    is reclassified from "open gap" to "accepted design boundary," so it will
    not be re-flagged as an unexplained defect in future reviews.
(+) A club evaluating a decision sees both facts clearly: whether the player
    fits sportingly, and what it would cost — without a hidden algorithm
    deciding how much the cost should discount the sporting verdict.
(-) A financially unviable deal can still verdict RECOMMENDED. Consumers of
    the API must apply their own budget judgment; the API does not do it for
    them yet.
(-) If a future phase does add financial-fit scoring, this ADR is superseded,
    not edited (R6).

## Alternatives rejected

- **Silent abstention on tight budget margin** (e.g., downgrade to
  `INSUFFICIENT_DATA` above some fee/budget ratio): rejected because the
  specific ratio is a product decision with no existing precedent in this
  codebase, and picking one without that input would be exactly the kind of
  unrequested, invented behavior the project's engineering norms warn against.
- **Full weighted financial-fit component** blended into the verdict
  alongside `rules_component`/`model_component`: rejected for now as a larger
  scoring-methodology change requiring its own design, calibration evidence,
  and ADR — not something to improvise inside a remediation pass.
