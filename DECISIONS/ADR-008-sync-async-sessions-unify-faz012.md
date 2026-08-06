# ADR-008: Sync (tenant) and async (engine) sessions coexist; unify at FAZ 012

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: FAZ 012, RISK-002 (session duality), ADR-005 · **Supersedes**: —

## Context
The inherited foundation has two persistence paths: the async engine stack
(`SessionFactory`, async SQLAlchemy, `AsyncSession`) and the sync tenant
feature (`scout.common.db` `build_engine`/`sessionmaker`, plain `Session`).
Both are real and tested-by-import.

## Decision
For now both coexist and are accepted: engine stack async, tenancy sync.
A single session machinery decision is mandated **at FAZ 012** — either the
sync seam is folded into the async stack or vice versa; no third session
pattern may be introduced before then.

## Consequences
(+) Tenancy scaffold keeps working without blocking the decision engine.
(+) FAZ 012 can pick the winner with real usage evidence.
(-) Two sets of engine/session code to maintain until then.
(~) `scout.common.db` already hosts both engines (shared Base + mixins) —
    it is the natural futures seat for the unified seam.