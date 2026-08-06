# 02 — Database

## 1. Storage split

| Store | Contents | Engine |
|-------|----------|--------|
| **Curated features + decision OLTP** | players, clubs, roles, competitions, league strengths, **contextualized metrics**, decisions, evidence, registry, audit | PostgreSQL (strong consistency, versioning) |
| **Raw tracking** | positional streams, ball/player x,y at Hz | Object storage (Parquet), columnar analytics (DuckDB/ClickHouse) — *later milestone, adapter-only now* |
| **Cache** | league-strength baselines, role-fit fragments | Redis (dedicated keys, TTL) — *introduced when load demands* |

## 2. Conventions

- All PKs are **UUID**. ORM-created rows use `uuid.uuid4`; direct SQL ingestion
  must provide an explicit UUID until a server-default migration is adopted.
- Every table has `created_at`, `updated_at`, `source`, `version`.
  - `source` = provenance namespace (e.g. `tracking:skillcorner`, `admin:manual`, `model:rules-v1`).
  - `version` = schema/definition version STRICTLY matches the metric/model definition it was computed with.
- Time columns are `timestamptz`. Money in integer minor units. Orientations: `x,y` normalized `[0,1]` pitch, `0..1` for all indices.
- **No JSON abuse.** Only config-encoded fields (hyperparameters, explainer prompt fragments) may use `jsonb`, and always with a companion `version` column.

## 3. Tables

### Identity / market
```
players       (id, full_name, birth_date, nationality, preferred_foot,
               position, market_value_minor, contract_until, status,
               created_at, updated_at, source, version)
clubs         (id, name, short_code, country, competition_id FK,
               budget_minor, tactical_formation, style_tags, ...)
competitions  (id, name, country, tier, domain, is_national_team)
```

### Context / strength baselines
```
league_strengths (id, competition_id FK, season, league_strength_index,
                  methodology, created_at, updated_at, source, version)
  UNIQUE (competition_id, season, version)  -- time-banded, re-baselined, versioned
```

### Roles (the demand model)
```
roles          (id, name, category, formation_context, description,
                created_at, updated_at, source, version)
role_requirements (id, role_id FK, metric_key FK, weight, direction,
                   target, semantics)
  -- normalized requirement profile: role-fitting is a weighted check
  -- direction ∈ {higher_is_better, lower_is_better}
```

### Metrics (the supply model, contextualized)
```
metric_definitions (id, metric_key UNIQUE, family, units, aggregation,
                    normalization, description, version)
player_season_metrics (id, player_id FK, metric_key FK, competition_id FK,
                       season, role_id FK, game_state, opponent_quality_index,
                       league_strength_index, value, per90, deviation (std),
                       minutes, samples, reliability, confidence,
                       created_at, updated_at, source, version)
  INDEX (player_id, season), (player_id, role_id, season),
  (metric_key, competition_id, season)
```
> One **normalized row per (player, metric, context bucket)**. No arrays.
> Queries filter on `opponent_quality_index`, `league_strength_index`,
> `game_state`, role — everything contextual, nothing averaged blindly.

### Decisions (the answer, auditable)
```
decisions  (id, club_id FK, player_id FK, role_id FK,
            verdict, score, probability, confidence, ci_low, ci_high,
            rules_component, model_component, model_version, training_version,
            data_quality_grade, rationale, created_by, status,
            created_at, updated_at, source, version)
  INDEX (club_id, player_id, role_id), (player_id), (model_version, created_at)
decision_evidence (id, decision_id FK, metric_key, raw_value, percentile,
                   norm_value, feature_importance, explanation,
                   created_at, updated_at, source, version)
  INDEX (decision_id)
model_registry (id, model_name, model_version, training_version,
                artifact_uri, trained_at, params jsonb, metrics_snapshot jsonb,
                status, created_at, updated_at, source, version)
  UNIQUE (model_name, model_version)
```

### Security / audit
```
users            (id, email UNIQUE, password_hash, display_name, active)
user_roles       (id, user_id FK, role_name)   -- RBAC: scout, lead, analyst, admin
tenant_memberships (user_id FK, tenant_id FK, role_name, active)
auth_sessions    (user_id FK, jti UNIQUE, expires_at, revoked_at)
api_keys / oauth (out of initial scope; JWT plus server-side session state)
audit_events     (id, actor, action, entity_type, entity_id, before, after,
                  created_at)
raw_manifests    (dataset_id FK, object_key UNIQUE, content_sha256, byte_size,
                  media_type, acquired_at, provider_version, purpose, immutable)
```

## 4. Indexing rationale

- Decision list filters/sorts are the hottest path → composite index on
  `decisions (club_id, player_id, role_id)` plus `model_version`.
- Metric slice queries → `(player_id, role_id, season)`.
- Versioned baselines → `league_strengths (competition_id, season, version)`.
- Bitmap-friendly integer seasons (`season` = `int`, e.g. `2024` = 2024–25).

## 5. Migrations

Alembic, **async, linear, forward-only.** House style (FAZ 016, R2026-014):

- `backend/migrations/` — `env.py` resolves the URL from the one Settings
  contract (`scout.common.config.set_settings` / `SC_DATABASE_URL`), never
  hardcoded; `target_metadata = Base.metadata` with every ORM module imported;
  `compare_type`/`compare_server_default` on; offline `alembic upgrade head
  --sql` works too.
- Revision ids are readable (`0001`, `0002`) and chained:

  | rev | name | content |
  |-----|------|---------|
   | 0001 | `0001_initial_schema` | reviewed initial OLTP schema |
   | 0002 | `0002_audit_events_worm` | hand-authored audit WORM triggers |
   | 0003 | `0003_football_reference_data` | football reference and provenance tables |
   | 0004 | `0004_player_identity` | aliases, provider mappings, memberships and resolutions |
   | 420121374128 | `provenance_server_defaults_faz_019` | provenance server-default reconciliation |
   | 0005 | `0005_tenant_memberships` | authenticated memberships, sessions, constraints and replay registry link |
   | 0006 | `0006_raw_manifests` | immutable raw object manifests |
   | 0007 | `0007_decision_context` | financial decision context and budget checks |
   | 0008 | `0008_decision_idempotency` | tenant-scoped decision idempotency keys |
   | 0009 | `0009_raw_manifest_worm` | raw_manifests store-level WORM triggers (Phase 020 Claude follow-up) |
   | 0010 | `0010_player_search_index` | pg_trgm GIN indexes for player name/nationality search (Phase 020 Claude follow-up) |
   | 0011 | `0011_app_role_separation` | non-owning `scout_app` role (RISK-018 owner-bypass fix) — app/test DML only, no ALTER/TRIGGER rights on WORM tables (Phase 020 Claude follow-up) |
   | 0012 | `0012_provider_ids_referential_check` | BEFORE INSERT/UPDATE trigger validating `provider_ids.entity_id` against its `entity_type`'s real table (RISK-025) |
   | 0013 | `0013_provenance_history` | append-only `provenance_history` table (WORM) capturing pre-change snapshots of `licenses`/`providers`/`datasets` before every UPDATE (RISK-030) |
   | 0014 | `0014_club_country_consistency` | BEFORE INSERT/UPDATE trigger requiring `clubs.country` to match `countries.name` for `clubs.country_id` whenever set (RISK-032) |
- Workflow: `make migrate` (upgrade head) · `make make-migration name="..."` (autogenerate) · `make migration-check` (**drift gate**: `alembic check` — models vs DB must match) · `make migration-history`.
- Every migration that alters a baseline (league-strength methodology, metric
  definition) must bump `version` and trigger a **re-baseline job** — never an
  in-place silent rewrite. Golden regression records pin old outputs
  (see `05-testing.md`).
- **WORM note**: the application role cannot update/delete/truncate audit rows
  through the normal path and migration tests prove the triggers. A PostgreSQL
  table owner can disable user triggers — migration `0011` closes this by
  creating a non-owning `scout_app` role (SELECT/INSERT-only on
  `audit_events`/`raw_manifests`, no ownership) that the app connects as via
  `SC_DATABASE_URL`, while Alembic uses the owning role via
  `SC_MIGRATION_DATABASE_URL`. Verified: `scout_app` gets `permission denied`
  on both `ALTER TABLE ... DISABLE TRIGGER USER` and a direct `UPDATE`. An
  independent chain-head anchor (a durable signature outside PostgreSQL)
  remains open (RISK-018 tail).

## 6. Migrations in tests

`SC_TEST_DATABASE_URL` DB-gated tests assert the chain itself
(`tests/test_migrations.py`): DROP SCHEMA -> `alembic upgrade head` -> checks
the 34 application tables + `alembic_version` (35), the WORM trigger names,
constraints and rejection of UPDATE/DELETE/TRUNCATE. Other DB-gated tests
initialize the migration-built schema once and reset the dedicated test
database with triggers temporarily disabled; production never uses that reset.
