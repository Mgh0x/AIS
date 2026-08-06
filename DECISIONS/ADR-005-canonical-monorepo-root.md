# ADR-005: Single canonical monorepo package root (`backend/src/scout`)

- **Status**: accepted · **Date**: 2026-08-04 · **Decision makers**: engineering lead
- **Relates**: RISK-001 (resolved) · **Supersedes**: —

## Context
FAZ 001/002 inherited a split-brain layout: a decision foundation in
`src/scout` and a parallel monorepo scaffold in `backend/src/scout`. Two
import roots collided; the Makefile already pointed at the `backend/` package.

## Decision
`backend/src/scout` is the **only** canonical package root. All foundation
layers moved into it (common/shared/domain/application/infrastructure/
features/api). Root `src/` and root `pyproject.toml` removed
(`backend/pyproject.toml` is the single manifest). Tooling runs from
`backend/` (uv, `make`).

## Consequences
(+) One import root, one manifest, no split-brain edits.
(+) Dockerfile/Makefile targets agree on `scout.api.main:app`.
(-) Legacy references in memory docs must point to `backend/` (done FAZ 002).
(~) Async engine + sync tenant modules share the root but keep separate
    sessions until ADR-008 unifies them.