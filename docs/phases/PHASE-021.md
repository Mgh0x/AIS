# FAZ 021 — Open Data Ingestion Contract

**Status:** COMPLETE · **Date:** 2026-08-07
**Scope (ROADMAP):** Research real open-data sources against a license-checked
bar; build the ingestion boundary (state machine, run ledger, capability
register with zero-vs-unknown semantics) around the FAZ 020.1 design contracts
(ADR-021/ADR-022, `ingestion_ports.py`); land one raw payload end-to-end through
the existing licensing gate + WORM manifest with a real checksum.
**Prereqs:** FAZ 020.1 (contracts) · **Next:** FAZ 022 (StatsBomb Open Data
Adapter)

---

## 1. Objective

Implement the FAZ 021 acceptance criteria from `ROADMAP.md` row 21 and
`docs/audits/PHASE-020-1-FINAL-GATE.md` §7:

1. **A named, license-checked open data source** — researched and registered as
   a verified dataset (not guessed): StatsBomb Open Data.
2. **A concrete adapter implementing `application.ingestion_ports.ProviderAdapterPort`.**
3. **End-to-end proof of one raw payload** through the existing licensing gate
   (`assert_ingest_allowed`) and WORM manifest (`register_raw_manifest`) with a
   real SHA-256 — not a stub.
4. **Rollback = additive**: no schema change to existing tables; safe to
   disable without data loss.
5. **Conformance to ADR-021 and ADR-022** (binding, not advisory).

---

## 2. Research

| Ref | Source | Key Finding |
|-----|--------|-------------|
| R2026-021 | [StatsBomb Open Data](https://github.com/statsbomb/open-data) (LICENSE.pdf, official repo docs, community label claim) | The repo distribution is governed by a **custom user agreement** (installation/use implies acceptance; attribution recorded; redistribution restricted). The frequently-cited "CC BY-SA 4.0" label is a community attribution that does **not** override the repo's license terms — the proof is the repository's own LICENSE file, which is what governs. **Commercial use and export axes are unverified** → fail closed for those purposes. |
| R2026-021 | [Wyscout public dataset](https://figshare.com/collections/...) (CC BY 4.0, accessed 2026-08-07) | Wyscout's public events dataset is published on figshare under **CC BY 4.0** — the cleanest license of the surveyed candidates. Not wired this phase; retained as the FAZ 022 option set. |
| R2026-021 | OpenLigaDB public API | Service is live but the dataset has **no explicit data license** — fails the license-checked bar and is therefore not a candidate. |
| R2026-021 | Raw-lake design patterns (content-addressed layout, immutable manifests, checksummed objects) | Surveyed to bound roughly the FAZ 023 lake layout: content-addressed objects + WORM manifest registry + per-object checksums. FAZ 021 implements the port (`RawArtifactStore`) and a dev/fidelity store only; the lake itself is FAZ 023. |

Full citations with URL + access date live in `RESEARCH_LOG.md` (R2026-021).

**License posture adopted**: no provider bytes were downloaded into this
repository; every fixture is synthetic. StatsBomb Open Data is registered in
the seed as `verified` with purpose-permissions `{research, product_derived_metrics}`,
an `export_restrictions` note of share-alike/redistribution limits, and a
`verification_ref` pointing at R2026-021 stating that the FAZ 022 adapter gate
re-verifies the exact commercial/export terms before enrichment.

---

## 3. Architecture

New pieces, layered against the existing FAZ 019–20 surface:

```
ProviderAdapterPort (frozen in application/ingestion_ports.py, FAZ 020.1)
   └─ LocalArtifactAdapter                 infra/ingestion/adapters/local.py
        fetch(resource_ref=…, keyword-only) -> RawPayload  (real bytes from a
        verify(payload) -> sha256)                          read-only local mirror)
        declared_purpose() -> INGEST                         → flows through the
                                                              existing gate
 RawArtifactStore (port) ── LocalFileRawArtifactStore         infra/ingestion/storage.py

 IngestionService (infra-agnostic)          application/ingestion.py
   ingest_resource(∎)  : guard → fetch → validate → land
   declare_capability / get_capability / list_capabilities

 IngestionRepository → SQLIngestionRepository  infrastructure/db/repositories/ingestion.py
 domain: IngestionState + IngestionRun + assert_valid_transition   domain/ingestion/entities.py
 domain: DataCapability + AvailabilityStatus + CapabilityDeclaration
 DB (migration 0015, additive):
   ingestion_runs           — one row per (dataset_id, object_key), update-in-place
   dataset_capabilities     — capability/availability facts, zero-vs-unknown preserving
```

Principles applied:

- **The service is the only sanctioned path.** An adapter cannot touch the
  manifest or gate; `ingest_resource` is the single orchestration point and it
  is the service that recomputes SHA-256 and compares it against the adapter's
  digest (a corrupt or lying adapter surfaces as a recorded `CHECKSUM_FAILED`,
  never as a bad manifest).
- **Expected failures are recorded, not raised.** LICENSE_DENIED /
  FETCH_FAILED / VALIDATION_FAILED / CHECKSUM_FAILED / STORAGE_FAILED are
  terminal run states; a run that was never stored can never be confused with a
  `READY_FOR_NORMALIZATION` artifact.
- **State machine** is enforced in the pure domain: DISCOVERED → FETCHED →
  VALIDATED → STORED → READY_FOR_NORMALIZATION, with failure terminals
  reachable from any state and illegal transitions raising `ValueError`.
- **Zero vs unknown is a DB-level invariant**: `count` is nullable, the CHECK
  constraints pin the capability/status vocabularies, `count IS NULL` with a
  non-`PROVIDED` status means "unknown", never zero, and a status of
  `PROVIDED` with a NULL count means "known available, coverage not yet
  counted". Seasons require a competition scope (the ADR-021 grain rule).
- **Existing tables are untouched.** Migration 0015 is purely additive; the
  WORM protections on `raw_manifests` are re-proven after a real FAZ 021
  ingest (`UPDATE` → store-level rejection).
- **ADR-022 temporal honesty**: all timestamps aware-UTC; `DTZ` lint on; the
  manifest's `acquired_at` is preserved, never rewritten.

---

## 4. Rollback (the FAAD row-21 criterion, §7)

- **Additive schema**: migration `0015` creates two new tables and modifies no
  existing table. Reverting it (`alembic downgrade 0014`) loses nothing that
  predates FAZ 021; the same constraint was verified for the FAZ 020 gate.
- **Disable-able without data loss**: the adapter, store, and service are plain
  new modules without wiring into any existing route or startup path. Unwiring
  `LocalArtifactAdapter` leaves every existing decision/provenance flow
  untouched. No provider bytes are ever downloaded; the mirror is local.

---

## 5. Migration 0015 — `ingestion_runs` + `dataset_capabilities`

Hand-authored, `down_revision = "0014"`, in lockstep with the ORM (verified by
`alembic check`):

| Table | Grain | Key points |
|-------|-------|------------|
| `ingestion_runs` | `(dataset_id, object_key)` unique | `state` CHECK mirrors the domain machine; `byte_size >= 0 OR NULL`; not WORM by design (runs advance through states); the app role gets normal DML via migration 0011's default privileges. `source`/`version` follow the shared ProvenanceMixin (NOT NULL, no default) — the repository stamps them on every write. |
| `dataset_capabilities` | `(dataset_id, capability, competition_id, season_id)` unique | capability/status vocab CHECK constraints; `count IS NULL OR count >= 0`; `competition_id IS NOT NULL or season_id IS NULL`; NULL-count semantics preserved by the mapper. |

Also touched during VALIDATE:

- `tests/integration/test_migrations.py` hard-coded the app-table set and
  count — extended by the two new tables and assert 38 (37 app + alembic_version).
- The migration was initially written with `server_default`s and a
  `String(16)` on `source`/`version` — these drifted from the shared
  `ProvenanceMixin` (no defaults, `String(32)`) that the rest of the suite
  uses. Corrected in the migration file (which was **unreferenced head, never
  applied anywhere**: dev DB still at 0014), then re-verified with
  `alembic check` on a from-scratch schema.

---

## 6. Tests

| Suite | Result |
|-------|--------|
| `tests/unit` | **282 passed** |
| `tests/integration` (real PostgreSQL, SC_TEST_DATABASE_URL + SC_MIGRATION_DATABASE_URL set) | **44 passed** |
| **Total** | **326 passed**, 1 pre-existing upstream Starlette/httpx warning (P2-06), 0 skipped, 0 failed |
| Coverage (`make coverage`) | **84.39%** total, branch/line vs the `fail_under=82` floor (this is the CI coverage gate) |

New integration fixture `tests/integration/test_ingestion_end_to_end.py` (10
tests) proves the acceptance path through real PostgreSQL and a real tmp-fs
store:

- **Named license-checked source lands with a real checksum** — the seeded
  `statsbomb-open-data` dataset, `LocalArtifactAdapter` reading one mirrored
  `competitions.json`, `LocalFileRawArtifactStore`, through
  `ProvenanceService.assert_ingest_allowed`, landing a WORM manifest whose
  `content_sha256` equals the service-computed SHA-256 of the actual bytes and
  whose bytes exist on disk.
- Duplicate unchanged re-ingest → duplicate no-op, exactly one manifest.
- Changed bytes under the same key → `CHECKSUM_FAILED`, original manifest/bytes
  intact (ADR-021 rule-2: provider version is identity, never an overwrite).
- Oversize artifact → `VALIDATION_FAILED` before the store; the store's own
  `save` refuses to clobber an existing object.
- Missing mirror artifact → `FETCH_FAILED`.
- Dataset flips to `blocked` → `LICENSE_DENIED`, no bytes written anywhere.
- Capability round-trip preserves `PROVIDED + count NULL` vs `NOT_PROVIDED`;
  the seeded capabilities expose the four PROVIDED/four NOT_PROVIDED facts.
- After a real FAZ 021 ingest, `raw_manifests` still rejects a direct
  `UPDATE` (WORM intact).

Unit coverage of the domain (`test_ingestion_domain.py`, 39) and service
(`test_ingestion_service.py`, 13) pins the state machine, the zero-vs-unknown
rules, size-guard/warning thresholds, lying-adapter detection, storage failure,
and mid-flight gate revocation.

---

## 7. Gate results

```
$ uv run ruff check src tests scripts migrations   → All checks passed!
$ uv run ruff format src tests migrations          → consistent (26 files normalised this phase incl. pre-existing debt)
$ uv run mypy                                      → Success: no issues found in 80 source files
$ uv run python scripts/constitution_check.py      → 0 fail(s), 0 warn(s)
$ uv run pytest tests/unit tests/integration      → 326 passed (real Postgres, owner/app role split)
$ make coverage                                    → 84.39% (≥82 floor)
alembic check (on a from-scratch migrated DB)      → No new upgrade operations detected
```

Docs detail: `tests/integration/test_migrations.py` proves the 38-table app
schema, WORM triggers, and drift-free autogenerate `alembic check`.

---

## 8. Findings

Fixed during VALIDATE (all pre-release, no committed code was harmed):

- **`ingestion_runs.source/version` NOT-NULL violation** — the repository never
  mapped the two ProvenanceMixin columns, so the first INSERT (as `scout_app`)
  failed. Fixed in `SQLIngestionRepository.save_run` by mapping
  `run.source` with the repo-wide `"ingestion-service"/"1"` fallback (same
  convention as `provenance.py`).
- **Idempotent run ledger was insert-by-UUID, not by key** — re-ingesting the
  same object hit the `uq_ingestion_run_key` unique constraint. `save_run` now
  upserts on `(dataset_id, object_key)` (the domain `run_key`), so the ledger
  holds the latest attempt.
- **Mypy narrowing** — `ingest_resource` passed a `RawPayload | None` into
  `_validate`/`_land`; narrowed by explicit impossible-state guards (not
  `assert`, which the repo's ruff `S101` forbids in `src`).
- **Migration/metadata drift** — the 0015 draft deviated from ProvenanceMixin;
  caught by `alembic check` and fixed before the migration was ever applied.

Corrected research claim: DATA_SOURCES earlier said "StatsBomb Open Data = CC
BY-SA 4.0 (verify at FAZ 22)"; R2026-021 shows the LICENSE.pdf is a custom
**user agreement** and the CC-BY-SA label is an optional community string, so
DATA_SOURCES.md and the seed's verification_ref now say exactly that and
FAIL-conclude on unverified commercial/export axes.

---

## 9. Acceptance-criteria evidence (FINAL-GATE §7)

| Criterion | Evidence |
|---|---|
| Named, license-checked open data source | `statsbomb-open-data` seeded as verified (source: R2026-021); Wyscout 4.0 recorded as the clean option; OpenLigaDB rejected (no license) |
| Concrete adapter implements `ProviderAdapterPort` | `infrastructure/ingestion/adapters/local.py` — `fetch(*, resource_ref)` keyword-only, `verify(payload)`, `declared_purpose()` |
| E2E proof through gate + WORM, real checksum | `tests/integration/test_ingestion_end_to_end.py` — full flow lands `raw_manifests` row whose SHA-256 equals the service-computed digest of the stored bytes |
| Rollback additive, disable-able, no data loss | §4; migration 0015 additive; new modules not wired anywhere; no provider bytes in-repo |
| Conforms to ADR-021 / ADR-022 | raw-grain bytes + manifest identity (provider version = identity, no overwrite); canonical event/appearance grain intentionally stays FAZ 022 work; aware-UTC timestamps, `acquired_at` preserved, DTZ on |
| No bypass | the service is the only path to `register_raw_manifest`; the adapter cannot write manifests, and `register_raw_manifest` re-verifies the gate internally |

Left for FAZ 022 onward: the real StatsBomb network adapter, canonical event/
appearance grain, object-lake layout (FAZ 023), per-competition capability
counts (they stay NULL = "available, not yet counted").

---

## 10. Memory updates

| Artifact | Change |
|----------|--------|
| `docs/phases/PHASE-021.md` | this report |
| `ROADMAP.md` | row 21 marked done with evidence pointer; row 22/23 remain pending |
| `PROJECT_STATE.md` | current phase → FAZ 021; head → 0015; table count 37 app / 38 total; 326 tests; coverage 84.39% |
| `ARCHITECTURE.md` | actual-state section: ingestion layer + migration head claim corrected (was stale at 0007) |
| `CHANGELOG.md` | FAZ 021 entry added |
| `RESEARCH_LOG.md` | R2026-021 (StatsBomb/Wyscout/OpenLigaDB + lake patterns) — already logged during the phase |
| `DATA_SOURCES.md` | StatsBomb row corrected to the custom user agreement; Wyscout row added |
| `RISK_REGISTER.md` | RISK-008 evidence updated: contract + adapter + e2e proof landed; real StatsBomb adapter / object lake remain FAZ 022–023 |