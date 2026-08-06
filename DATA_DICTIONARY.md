# DATA_DICTIONARY

> Bootstrap from the implemented metric registry (`domain/metrics/definitions.py`).
> Versioned; extended in FAZ 017/024/028. Percentile anchors are seed values
> that a re-baseline job replaces from real data with a version bump.

## Canonical metrics (registered keys)

| Metric key | Family | Units | Aggregation | Higher is better | Description | Version |
|------------|--------|-------|-------------|:---:|--------------|:---:|
| `progressive_carries_p90` | spatial | carries | rate | yes | Carries advancing ball toward goal, per 90 | 1 |
| `final_third_entries_p90` | spatial | entries | rate | yes | Entries/receptions into final third, per 90 | 1 |
| `expected_threat_p90` | spatial | xT | rate | yes | Expected threat contributed per action, per 90 | 1 |
| `pressing_intensity` | pressing | pressures/min poss | rate | yes | Pressure actions per min of opp. possession | 1 |
| `high_intensity_sprints_p90` | physical | sprints | rate | yes | High-intensity sprints, per 90 | 1 |
| `distance_covered_p90` | physical | km | rate | yes | Distance covered, per 90 | 1 |
| `aerial_duels_won_p90` | duels | duels | rate | yes | Aerial duels won, per 90 | 1 |

Norm anchors per metric are stored as quantile→value points and exposed by
`PercentileAnchors`; this table is authoritative for metric *meaning* and *version*.

## Entities (curated store — PostgreSQL)

| Table | Purpose | Key provenance fields |
|-------|---------|--------------------|
| `players` | identity + market context | source, version |
| `clubs` | club + league + budget + tactical system | source, version |
| `competitions` | league/tier/domain reference | source, version |
| `league_strengths` | time-banded strength index (competition, season, version) | source, methodology |
| `roles` + `role_requirements` | versioned demand model (weighted metric profile) | version |
| `metric_definitions` | metric meaning + norm anchors | version |
| `player_season_metrics` | contextualized metric rows (context envelope columns) | source, version |
| `decisions` + `decision_evidence` | auditable decision records | model_version, training_version |
| `model_registry` | pinned artifacts (params, metrics, artifact_uri) | model_version |
| `audit_events`, `users`, `user_roles` | security + audit | — |

## Raw layer (plan, FAZ 023)
Raw tracking/event payloads → immutable object storage with manifests/checksums;
never in PostgreSQL. This dictionary will gain canonical event + possession
schemas at FAZ 024/027.