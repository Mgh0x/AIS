# ADR-021: Canonical event/appearance grain (design contract for FAZ 021+)

- **Status**: accepted · **Date**: 2026-08-07 · **Decision makers**: engineering
- **Relates**: Phase 20.1 closure, RISK-022, H-002 residual scope · **Supersedes**: —

## Context

H-002 (independently found and fixed at the *metric-bundle* level in FAZ 020:
`load_bundle` now filters `competition_id`/`metric_version`, minutes use
`max()` not `sum()` across game states) identified a deeper, still-open gap:
there is no canonical definition of what one "event" or one "appearance" *is*
at the raw/derived-data layer. Without that definition, FAZ 022's StatsBomb
adapter and FAZ 024's canonical event schema have no contract to build
against, and the same competition/version/game-state mixing that H-002 fixed
for metrics could silently recur at the event layer.

Phase 20.1 does not implement ingestion. This ADR freezes the grain
*definition* so FAZ 021-024 have an unambiguous target — resolving the
Phase 20/21 circularity flagged in the Phase 20.1 task: Phase 20 requires the
*contract* to exist, not the StatsBomb adapter itself.

## Decision

An **appearance** is uniquely identified by the tuple:

```
(match_id, player_id, competition_id, season_id, provider_id, provider_version)
```

An **event** is uniquely identified by:

```
(match_id, event_index, provider_id, provider_version)
```

where `event_index` is the provider's own strictly-increasing sequence
number within the match (not a derived timestamp — providers disagree on
clock precision; ordering is provider-native until FAZ 025 normalizes it).

Rules binding every future ingestion and derivation:

1. **No aggregation crosses a `(competition_id, season_id, provider_version)`
   boundary silently.** Any query or job that combines appearances/events
   across more than one of these must say so explicitly in its output
   (matches the "nine realities never conflated without disclosing
   composition" constitutional principle already enforced for metrics).
2. **`provider_version` is part of identity, not metadata.** Re-ingesting a
   corrected provider release creates new appearance/event rows under the
   new version; it does not overwrite the old ones (matches the raw-manifest
   immutability principle already enforced at the byte layer, migration
   0009).
3. **Minutes, counts, and any derived per-appearance metric are computed
   from the appearance grain directly** — never summed across game-state or
   provider-version rows the way the pre-fix metric bundle did. Any future
   metric table's grain must be a strict superset of the appearance grain
   above, never a coarser one.
4. **`match_id` is canonical per competition edition**, not global — the
   same fixture reported by two providers gets two `match_id`s until an
   explicit cross-provider match-identity resolution (same pattern as
   ADR-018's player identity resolution, not yet built for matches) links
   them. Do not assume provider match IDs are comparable across providers.

## Consequences

(+) FAZ 022's StatsBomb adapter and FAZ 024's canonical event schema have a
    frozen, unambiguous grain to implement against — no design decision left
    to make silently during ingestion coding.
(+) The exact class of bug H-002 fixed for metrics (competition/version
    mixing) cannot recur unnoticed at the event layer, because rule 1 makes
    it a contract violation, not an oversight.
(-) Cross-provider match identity resolution is explicitly deferred (rule 4)
    — until it exists, the same real-world match ingested from two providers
    is two distinct rows. This is honest, not a design failure: guessing a
    cross-provider match link without evidence would be the same class of
    fabrication error this project's constitution forbids for metrics.
(-) `event_index`-based ordering (not normalized time) means naive
    cross-provider event interleaving is not yet possible — FAZ 025
    (Coordinate & Time Normalization) is a prerequisite for that, not this
    ADR.

## Alternatives rejected

- **Global synthetic match/event IDs assigned at ingestion time**: rejected
  because it would silently assert cross-provider identity the project has
  no evidence for yet (see rule 4) — the same anti-pattern H-003's identity
  work explicitly moved away from (structural evidence alone is not proof).
- **Deferring grain definition entirely until FAZ 024**: rejected per this
  ADR's own purpose — FAZ 022's adapter would otherwise have no contract to
  target, recreating exactly the ambiguity that caused H-002.
