# 01 — Architecture

## 1. The one question

> **Should Club X sign Player Y for Role Z?**

Every subsystem exists to answer this one question with a **fully
auditable, replicable decision record**.

The system optimizes for **scalability, explainability, modularity,
maintainability, correctness, and reproducibility**. Never speed, never
succinctness.

## 2. Governing decisions

| # | Decision | Rationale |
|---|----------|-----------|
| D1 | Clean (onion) architecture behind a FastAPI delivery layer | Domain stays I/O-free and testable; adapters swappable. |
| D2 | Feature-first package layout | A feature owns its domain + application + adapters. No god-modules. |
| D3 | Domain layer is pure Python (no ORM, no HTTP, no ML libs) | Guarantees business rules hold on any store, any runtime. |
| D4 | Ports (interfaces) in `application`; adapters in `infrastructure` | Dependency Inversion done at compile time via `Protocol`. |
| D5 | Decision pipeline is a synchronous orchestration use-case | The decision is small, bounded work; hot players cached. Async reserved for ingestion/model jobs. |
| D6 | Raw tracking data never lives in PostgreSQL | Tracking = object storage (Parquet/S3)+ columnar engines (DuckDB/ClickHouse). Postgres is the **curated-feature + decision OLTP** store. |
| D7 | Every prediction carries a versioned contract (prediction, CI, evidence, feature importance, training/model version, data quality) | Reproducibility + UEFA-audit requirement. |
| D8 | LLM is an *explainer adapter only* — never computes metrics | Hallucination guardrail. It receives verified records only. |

## 3. Layer map

```
┌──────────────────────────────────────────────────────────┐
│ api/            FastAPI delivery, JWT/RBAC, OpenAPI        │
├──────────────────────────────────────────────────────────┤
│ application/    Use-cases + ports (DecisionService, ...)   │
│                 Pipeline: rules-check → calibrated model    │
│                 → combine → [LLM explainer] → persist       │
├──────────────────────────────────────────────────────────┤
│ domain/         Entities, value objects, invariants,       │
│                 metrics envelope, role definitions          │
│                 (pure Python, zero I/O)                     │
├──────────────────────────────────────────────────────────┤
│ infrastructure/ SQLAlchemy + Alembic + repos, model         │
│                 registry, calibrated scorer, LLM adapter,   │
│                 tracking adapters (future), observability   │
├──────────────────────────────────────────────────────────┤
│ shared/         config (Pydantic Settings), base values,    │
│                 errors, UUIDs                               │
└──────────────────────────────────────────────────────────┘
```

Dependency rule: arrows point **inward**. `domain` imports nothing.

## 4. Decision pipeline (flow)

```
POST /v1/decisions {club_id, player_id, role_id, options}
        │
        ▼
DecisionService.create_decision()
  1. assemble ClubContext (budget, league, tactical system)
  2. assemble PlayerContext (identity, contract, fitness)
  3. load Role (requirement profile: metric_key → weight/target)
  4. load ContextualMetrics bundle for that player/season/role
     (each datum carries: opponent quality, league strength,
      game state, minute reliability, confidence, evidence, DG)
  5. rules_check(role, metrics)  → deterministic role-fit score
  6. calibrated_model.predict(features) → P(sign|role,club) + CI
     + feature importance (model/training version pinned)
  7. combine → DecisionScore (RECOMMEND/AVOID/INSUFFICIENT_DATA)
     with confidence + CI (width grows as reliability/quality drop)
  8. optional LLM explainer → rationale grounded in evidence ids
  9. persist decision + evidence + audit trail; return
```

## 5. Module layout

```
src/scout/
  config.py                     # Pydantic Settings, env-driven
  api/
    app.py, deps.py, v1/{routes,schemas}
  application/
    ports.py                    # Repository ports (Protocols)
    ml_ports.py                 # ProbabilityModel, RulesScorer, Explainer
    decisions/service.py        # orchestration use-case
    decisions/pipeline.py       # rules + combine + evidence assembly
  domain/
    players/, clubs/, competitions/,
    roles/, metrics/, decisions/, common/
  infrastructure/
    db/    (models.py, repositories.py, session.py, seed.py)
    ml/    (calibrated_model.py, rules_scorer.py, registry.py)
    llm/   (explainer.py)
    tracking/  (future)
  shared/  (errors.py, ids.py, value_objects.py)
```

## 6. Concurrency / performance posture

- FastAPI async delivery; **synchronous** DB via sync SQLAlchemy in a
  threadpool for the decision path (bounded, cacheable) OR async engine —
  decided per feature. Default: async engine + async repositories.
- N+1 prevention: repositories expose **batch/joined** loaders
  (`load_metrics_for(players, season, role)`). Regression tests assert
  query counts.
- Caching: decision fragments and league-strength baselines cached
  (TTL) since they are slow-moving. Decision *records* are never cached
  beyond the request — they are auditable facts.
- Large metric scans (10M players) read from the analytics store, never
  OLTP.

## 7. Configuration

Everything via environment (`Pydantic Settings`). No magic numbers in
code: rule weights, thresholds, MGU (minimum games underpinning),
opponent/league blending, model registry URI, LLM provider/guardrails are
config keys. See `docs/02-database.md` for versioned baselines.