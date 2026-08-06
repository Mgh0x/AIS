# ADR-013: Football reference data model

- **Status**: accepted · **Date**: 2026-08-06 · **Decision makers**: engineering and data leads
- **Relates**: FAZ 017, REQ-DATA-001 · **Supersedes**: —

## Context

The football universe needs stable federation, country, competition, season,
stage, venue, position and provider-identity concepts. Competition formats and
team participation change by season; a competition row must not encode all
historical structure.

## Decision

We model competition editions and stages explicitly, keep positions distinct
from tactical roles, and qualify provider identifiers by provider and entity
type. Country/team and participation relationships must be normalized before
provider ingestion expands beyond the seed universe.

## Consequences

(+) Format changes and provider bridges have explicit homes.
(+) National, women's, youth and reserve extensions can be added without
redefining the role taxonomy.
(-) The current foundation still requires temporal participation and team-type
extensions before broad ingestion.

## Alternatives rejected

- One competition row with ad-hoc format fields: loses season history.
- Provider IDs embedded in domain entities: leaks external vocabulary and makes
  identity collisions likely.
