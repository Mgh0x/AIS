# ADR-004: Two-source agreement drives confidence

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: SM-07, ADR-001 · **Supersedes**: —

## Context
A single component cannot signal its own failure. If only the rules component
(or only the model) decides, overconfidence is invisible.

## Decision
Final confidence = f(agreement between rules and model, reliability,
data-quality cap). The CI widens as reliability falls; confidence is capped by
the strictest data-quality grade. Absention (`INSUFFICIENT_DATA`) is emitted
when the MGU gate or agreement cannot sustain a defensible verdict.

## Consequences
(+) Divergent components visibly reduce certainty instead of hiding it.
(+) Abstention is a first-class, explainable outcome.
(-) Some borderline calls are reported as non-decisions.
(~) Combine weights/config are versioned via `CombineConfig`.