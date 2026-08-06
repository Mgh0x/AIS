# ADR-003: Tracking data never lives in PostgreSQL

- **Status**: accepted (implementation later) · **Date**: 2026-08-04
- **Decision makers**: engineering lead · **Relates**: FAZ 023

## Context
Raw positional (tracking) streams are huge and append-only. OLTP is for
curated features + decisions, not for raw event streams.

## Decision
Raw tracking lives in object storage/Parquet + columnar analytics; PostgreSQL
keeps curated contextual metrics and decision records. Provider adapters land
behind this split (FAZ 023+).

## Consequences
(+) Storage tiers match access patterns; ingestion milestone separates tiers.
(+) Rewriting to a dedicated analytics store later is cheap (porthole kept).
(-) Two storage surfaces to operate.
(~) Golden-record replay must cover both tiers.