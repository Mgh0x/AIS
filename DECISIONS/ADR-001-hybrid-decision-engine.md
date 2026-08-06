# ADR-001: Hybrid decision engine (rules + calibrated model + guarded LLM)

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: REQ-ENG-001/002, SM-01, SM-07 · **Supersedes**: —
- **Constitution link**: principle A.5 (LLMs explain verified outputs only)

## Context
The core question ("Should Club X sign Player Y for Role Z?") needs auditable
answers. Pure rules are explainable but rigid; pure learned models hide their
reasoning; LLMs hallucinate statistics.

## Decision
Three-stage pipeline — (1) deterministic role-fit rules over versioned norm
anchors, (2) calibrated GLM (registry-pinned artifact) for probability + CI +
feature importance, (3) combine step (agreement-weighted confidence,
reliability-scaled CI, MGU abstention gate); LLM explainer optional and
strictly evidence-grounded.

## Consequences
(+) Full auditability; confidence from two-source agreement.
(+) Portable model layer via `ProbabilityModel` Protocol.
(-) Model ceiling below deep ML.
(~) Every prediction ships components + versions + evidence.

## Alternatives rejected
- Model-only — fails UEFA audit (REQ-ENG-002).
- Rules-only — fails calibration SM-01.
- LLM-in-the-loop for numbers — fails truthfulness (REQ-ENG-002).