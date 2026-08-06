# ADR-002: Contextual metric envelope as a hard invariant

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: principle A.2 · **Supersedes**: —

## Context
Naked averages produce false comparisons across leagues, roles and game
states — the single biggest analytics failure in football recruitment.

## Decision
`ContextualMetric` is a dataclass with no optional fields (context mandatory
by construction) and validated invariants (`envelope.py`): opponent quality,
league strength, game state, reliability from minutes coverage, confidence,
CI (`ci_low <= per90 <= ci_high`), strictest data-quality grade, provenance.
Percentiles only via versioned `PercentileAnchors`.

## Consequences
(+) Correct, auditable comparisons.
(+) Never hide uncertainty — thin data widens the CI.
(-) Every pipeline must construct the full context (which is the point).
(~) Anchor re-baselining changes outputs → tracked as RISK-006.