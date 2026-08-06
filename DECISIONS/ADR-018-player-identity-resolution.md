# ADR-018: Player identity resolution

- **Status**: accepted · **Date**: 2026-08-06 · **Decision makers**: engineering and data leads
- **Relates**: FAZ 018, REQ-DATA-001 · **Supersedes**: —

## Context

Provider names, aliases and IDs are not reliable global identity keys. A false
merge corrupts every metric and decision attached to a player, while an
unresolved duplicate is safer than an invented person.

## Decision

Provider mappings are namespace-qualified. Matching is deterministic and
versioned, ambiguous pairs require human review, and merged rows remain as
redirected history. Shared provider evidence may auto-match only when the
mapping is valid and independently verified. Club overlap alone is not identity
proof.

## Consequences

(+) Ambiguity is visible and reversible rather than erased.
(+) Matching behavior can be calibrated with golden pairs when real data arrives.
(-) Identity operations require a complete dependent-repoint plan and review
workflow before automatic merging is enabled.

## Alternatives rejected

- Name plus date of birth as proof: legitimate duplicate people exist.
- Erase-merge: destroys evidence and makes correction impossible.
