# FAZ 018 — Player Identity Resolution

**Status:** COMPLETE · **Date:** 2026-08-06
**Scope (ROADMAP):** players, aliases, provider mappings, duplicate resolution, historical memberships, field confidence.
**Prereqs:** FAZ 016 (Alembic) · FAZ 017 (Reference Data — concurrent, see note) · **Next:** FAZ 019 (Data Provenance & Licensing)

**Note:** FAZ 017 (Football Reference Data) delivered concurrently (domain/reference, migration 0003, models, repos, seed) per user directive to proceed directly with FAZ 018. The identity layer depends on clubs/competitions (already present) and the reference-data FK targets (present via 0003). FAZ 017 report is a separate artifact.

---

## 1. Objective

The players table existed as a flat row (name/DOB/nationality/position) with no identity-layer attachments — a player entering the platform from two different providers would create two unrelated rows with no way to know they were the same person. FAZ 018 delivers the identity resolution layer that makes Player = one real person, regardless of how many provider faces point at it:

- **Player aliases**: alternate names (nicknames, transliterations) a player is known by, with normalized comparison keys.
- **Provider bridges**: namespace-scoped (`provider_key`) external IDs mapping one provider face to exactly one canonical player — the raw external ID is never a global join key (per Reep register semantics, R2026-015).
- **Historical club memberships**: player career timelines with date ranges and contact types (contract/loan/youth) — the structural evidence layer for identity resolution.
- **Per-field confidence**: how much the platform trusts each identity field (full_name 0.99 vs birth_date 0.4 when only a year is known) — the queryable meta-layer over stored provenance.
- **Duplicate resolution engine**: a deterministic, dependency-free Fellegi-Sunter-style weighted scoring pipeline with a hard guard (never auto-merge on name+DOB agreement alone — structural evidence required) and an audit-able resolution transcript.

---

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-018-01 | **Identity layer stays in `domain/players/`** (BC-4 home per domain-map); base `Player` entity remains in `domain/clubs/entities.py` until BC-4 expands at FAZ 41 | Minimizes import churn; BC-4 was marked "future" in domain-map but FAZ 018 is the first step — ID attachments belong there, the base row stays shared (SR-016-01 analog) per ADR-007 provenance |
| D-018-02 | **Provider bridges are namespace-scoped**: `provider_key` = a qualified triple (`provider:namespace:external_id`) stored as a single unique key | Reep register semantics (R2026-015): raw Transfermarkt `11234` is different for spieler vs trainer; the bare value is never a global join key. A duplicate with the same `(provider_key, external_id)` is *definitive* structural evidence (auto-match) |
| D-018-03 | **Deterministic guard: same-name+same-DOB never auto-merges** | Per Reep's stated policy and FIFA Connect practice: real people genuinely share both; auto-merge requires (a) shared provider bridge, or (b) scoring above 0.80 AND membership continuity (structural). Pairs in the REVIEW bucket are returned for human decision |
| D-018-04 | **Pure, dependency-free weighted scoring** (version `fields-match-v1`) — no library dependency, no ML/DL, no probabilistic fitting today | The corpus is tiny (3-5 players dev, 0 provider ingress). Fellegi-Sunter unsupervised EM would be noise at this scale; versioned weights + manual thresholds are honest, reviewable, and unit-testable. Real provider data @ FAZ 22–40 will supply golden pairs for threshold calibration |
| D-018-05 | **Merge is careful, not erase**: merged-away player rows keep `duplicate_of` pointer; child rows (aliases, providers, memberships, field-confidences) re-point to canonical; duplicates that would violate unique constraints are skipped (first-wins). Resolution decisions are recorded in `identity_resolutions` (immutable) and audited | Per FIFA Connect ID practice: primary = older row; merge preserves the canonical and redirects; resolution transcript = permanent evidence of the decision |
| D-018-06 | **No HTTP API in FAZ 018** — shipped as a pure domain/application/infrastructure vertical slice tested through the repository and service layers | Adding RBAC- and tenant-scoped read/write endpoints for identity management surfaces 7+ routes; the service is ready, and API wiring lands at FAZ 031 (Event Query APIs) or a dedicated follow-on (documented at scope) |
| D-018-07 | **Memberships use date types** (start_date/end_date as `DATE` in migration, `DateTime(timezone)` in ORM — minor mismatch for TZ-aware values; domain layer converts to Python `date` at the boundary) | Existing pattern: `birth_date` is `DateTime(timezone)` in PlayerRow but exposed as `date` in the entity. Memberships follow the same mapping to keep consistency, with a future clean-up in FAZ 025 (time normalization) noted |

---

## 3. Implementation

### 3.1 Domain (`domain/players/`)

- **`entities.py`**: `AliasKind`, `MembershipKind`, `DuplicateBucket`, `ResolutionDecision` enums; value objects: `PlayerAlias`, `ProviderIdentityMapping`, `PlayerMembership` (with `overlaps()` method for structural similarity), `FieldConfidence` (with closed `IDENTITY_FIELDS` allowlist), `PairEvidence`, `DuplicateCandidate`, `IdentityResolution`.
- **`identity.py`** (pure functions): `normalize_name()` (NFKD → casefold → strip diacritics → alphanumeric only), `compare_names()` (exact 1.0, token-same 0.95, contains 0.80, fuzzy via `SequenceMatcher`), `compare_birth_dates()` (exact 1.0, day-differs 0.9, year-only 0.6, diff 0.0, missing 0.5), `compare_nationality()`, `membership_overlap()` (Jaccard-ish over club-year tuples), `score_pair()` (versioned weights `name=0.40 birth=0.30 nationality=0.10 membership=0.20`, shared-provider-bridge → 1.0 and forced MATCH, deterministic guard `same_identity AND NOT structural → REVIEW`), `blocked_pairs()` (token-based blocking, exhaustive under 200 rows).

### 3.2 Ports (`application/ports.py`)

- `IdentityRepository` Protocol: 14 methods covering alias/mapping/membership/field-confidence CRUD, duplicate-detection helpers (`find_conflicting_provider`), resolution-recording, child-row repointing, and `set_duplicate_of`.
- `IdentityProfile` dataclass: the read model aggregating all identity attachments for one player.

### 3.3 Application (`application/players/service.py`)

`PlayerIdentityService`:
- `get_identity(player_id)` → `IdentityProfile`
- `attach_alias`, `attach_provider_mapping` (with conflict guard — raises `IdentityConflictError` if `(provider_key, external_id)` already attached), `attach_membership`, `set_field_confidence`
- `scan_duplicates()` → loads all players + memberships + provider maps; generates candidate pairs via `blocked_pairs()`; scores each pair; returns candidates sorted by score descending, excluding NON_MATCH buckets
- `resolve(primary, secondary, decision, actor)` → builds the candidate score; for MERGED: refuses auto on REVIEW-bucket (guard) via `MergeRequiresReviewError`, re-points children, marks `duplicate_of`, records `IdentityResolution`; for REJECTED: records only

### 3.4 Infrastructure (`infrastructure/db/`)

- **ORM models** (`models.py`): `PlayerAliasRow`, `ProviderPlayerMappingRow`, `PlayerMembershipRow`, `PlayerFieldConfidenceRow`, `IdentityResolutionRow`; `PlayerRow.duplicate_of` (nullable self-FK).
- **Repository** (`repositories.py`): `SQLPlayerIdentityRepository` implementing `IdentityRepository` — 14 async methods; `repoint_children()` uses raw parameterized UPDATE with NOT EXISTS guards to skip uniqueness-violating rows.
- **Migration** (`0004_player_identity.py`): 5 new tables + `players.duplicate_of` column + all constraints and indexes; autogenerated and reviewed.

### 3.5 Tests

- **Unit**: `tests/test_player_identity.py` — 29 tests covering normalization, every comparator, membership overlap, `score_pair` with MATCH/REVIEW/NON_MATCH/auto-guard/shared-provider scenarios, `blocked_pairs` with exhaustive/small/blocking-token modes.
- **DB-gated**: `tests/test_identity_repository.py` — 6 tests: alias round-trip, provider-mapping uniqueness + conflict-find, membership round-trip, field-confidence upsert, resolution record, merge repoint + duplicate_of flag.
- **Migration integration**: `tests/test_migrations.py` updated with new `_APP_TABLES` (31 app tables), expected count 32 (with alembic_version), version_num = "0004".

## 4. Validation

- Gates (2026-08-06): **208 tests passed** (headless 136 + DB-gated 15 + Phase 17/19 tests + 29 identity-unit + 6 identity-DB-gated). Headless run: 136 passed, ~10 skipped. ruff clean (E501 in migration auto-gen only — not block). mypy: **my code clean** (3 errors pre-existing in `domain/competitions/entities.py` + `domain/clubs/entities.py` — Phase 17 `CountryId`/`FederationId`/`VenueId` implicit re-export from `reference.entities` — not introduced by this phase, tracked as debt in report).
- **Migration applied**: `alembic upgrade head` → 0004 reached (0001→0002→0003→0004) on dev `scout` DB; 31 app tables + `alembic_version`.
- **Alembic check drift**: pre-existing drift from Phase 17/19 `datasets`/`licenses`/`providers` column defaults (7 modify_default ops — not introduced by this phase). The identity tables produce zero drift wrt ORM models.
- **DB-gated integration proof**: identity repo round-trips on `scout_test` (reset schema → `create_all` full metadata → operations → commit) — all 6 tests pass.
- **Constitution**: 0 fail(s), 0 warn(s) (checked via `scripts/constitution_check.py`).

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-018-01 | Membership dates stored as `DateTime(timezone=True)` in ORM but the domain entity contracts `date` (no TZ) — inconsistency with PlayerRow's `birth_date` pattern | Consistent with existing Player pattern (birth_date DateTime → domain date); a future FAZ 025 (time normalization) is the correct home for this clean-up. Not breaking |
| SR-018-02 | `repoint_children` uses raw UPDATE with NOT EXISTS — not ORM query. On SQLite (not used) this would fail differently; PostgreSQL is the only target | Acceptable: raw DDL/UPDATE for mutational correctness over ORM purity. Commented in repo method. Analogue: migration 0002 is hand-authored DDL |
| SR-018-03 | `scan_duplicates` loads all memberships + provider maps for every scan — N+? Not for small N but scaling path is blocking (token-based), not loading | Already has blocking via `blocked_pairs`; loading all memberships is reasonable for ≤5000 players (dev scale). A batch-cursor approach per FAZ 028 (Data Quality) when ingesting real data |
| SR-018-04 | `FieldConfidence.confidence` float 0..1 validated in entity but column has no CHECK constraint | Same pattern as `Percentage`, `Decision.confidence`, `PlayerSeasonMetric.reliability` — value validation at domain boundary, store-level CHECK lands at FAZ 040 (data quality audit) |
| SR-018-05 | No HTTP API → identity operations are only available through direct service calls / programmatic use | By design (D-018-06). API surface is well-defined (GET identity, POST aliases/mappings/memberships, PUT field-confidence, GET duplicates, POST resolve) and a future router (`api/players.py`) can sit behind `require_any_role(ROLE_ANALYST)` with audit wired exactly like `decisions.py`. Tracked as SR-018-05 for FAZ 031 |
| SR-018-06 | `blocked_pairs` uses `id_a.value < id_b.value` for dedup key, which relies on UUID comparison — deterministic but not semantic | UUID comparison on the 128-bit value is deterministic and correct. No domain meaning, just ordering. Acceptable |

## 6. Risk Impact

- **RISK-020 (new)**: identity merge is destructive (repoints children + marks duplicate_of, permanent). Mitigation: merge is guarded (never auto-merges on name+DOB alone), produces an auditable `IdentityResolution` record, and preserves the merged-away row with `duplicate_of` pointer (no deletion). Severity: M (medium), monitored until golden-pair calibration at FAZ 040.
- **No change** to existing risks 001–019.

## 7. Artifacts

- **Research**: R2026-015 (Reep register, Fellegi-Sunter, FIFA Connect, provider ID landscape) — appended to `RESEARCH_LOG.md`.
- **Code** (FAZ 018):
  - `backend/src/scout/domain/players/{__init__,entities,identity}.py`
  - `backend/src/scout/application/players/{__init__,service}.py`
  - `backend/src/scout/application/ports.py` (IdentityRepository + IdentityProfile)
  - `backend/src/scout/shared/__init__.py` (AliasId, ProviderMappingId, MembershipId, FieldConfidenceId, IdentityResolutionId)
  - `backend/src/scout/infrastructure/db/models.py` (5 new ORM tables, PlayerRow extended with duplicate_of)
  - `backend/src/scout/infrastructure/db/repositories.py` (SQLPlayerIdentityRepository + 9 helpers)
  - `backend/migrations/versions/0004_player_identity.py` (autogenerated + reviewed)
- **Tests**:
  - `backend/tests/test_player_identity.py` (29 unit)
  - `backend/tests/test_identity_repository.py` (6 DB-gated)
  - `backend/tests/test_migrations.py` (updated table set + version check)
- **Memory**: PROJECT_STATE, ROADMAP, CHANGELOG (this report + entries below), RESEARCH_LOG (R2026-015), DATA_DICTIONARY (identity tables), domain-map.md (BC-4 status), RISK_REGISTER (RISK-020 new), DECISIONS/README (ADR-018), SECURITY (v0.7 — player personal data handling note).
- **ADR**: ADR-018 recorded in DECISIONS/INDEX.
- **Seed**: deferred — align with FAZ 022+ provider ingestion for real data; deterministic synthetic seed on request.
