# ADR-006: Enforceable engineering-constitution gates

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: ENGINEERING_CONSTITUTION v0.2, RISK-014 · **Supersedes**: —

## Context
A prose constitution is not enforceable. Prior to FAZ 003, ruff had 32
violations and mypy-strict had never passed; "validated" claims were
re-proven by hand each phase (RISK-012).

## Decision
`make constitution` is the gate: `constitution_check.py` (R1–R5, AST-based)
+ `ruff check` + `mypy --strict`. Gate failure blocks phase sign-off.
R5 (magic numbers) is warn-only; debt tracked in RISK_REGISTER (RISK-015).

## Consequences
(+) Mechanical rules R1 (dependency direction), R2 (table hygiene),
    R3 (no TODO markers), R4 (no bare print) are enforced every phase.
(+) Type hygiene is a standing gate, not a one-off.
(-) Gate is local-only until CI lands (RISK-014, owner FAZ 007).
(~) W5 warnings are policy-limited to domain magic numbers.