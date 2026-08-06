# FAZ 019 — Data Provenance & Licensing

**Status:** COMPLETE · **Date:** 2026-08-06
**Scope (ROADMAP):** providers, licenses, datasets, lineage_links; compliance gate; API router.
**Prereqs:** FAZ 016 (Alembic) · FAZ 017 (Reference Data) · **Next:** FAZ 020 (Foundation Audit I)

---

## 1. Objective

Deliver a machine-readable licensing ledger (`licenses`, `providers`, `datasets`, `lineage_links`) that every data-ingestion adapter must pass before a single byte lands in the platform (RISK-008/REQ-DATA-002). The ledger records the *documented, verifiable* obligations of each data source — exact license terms, tri-state boolean flags for use rights, provider verification status, dataset attribution string, export restrictions — and an executable `assert_ingest_allowed` gate that blocks ingest when compliance conditions are violated.

---

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-019-01 | **Obligations are tri-state** (`bool\|None`): `None` = the license/agreement is *silent* on that dimension | Custom agreements (StatsBomb LICENSE.pdf) and commercial contracts often don't mention redistribution or AI training; guessing `True` or `False` is legally dangerous. `None` is the honest answer and is treated as non-conformant (`_has_recorded_obligations` returns `False`, which blocks ingest) |
| D-019-02 | **Compliance profile is recomputed live, not cached at registration time** | A provider's verification status can change (unverified → blocked) or a license's terms can be re-interpreted; the `build_compliance_profile` function takes live ledger rows and runs the gate fresh on every call — no stale snapshot risk |
| D-019-03 | **`open_definition_conformant` is a metadata flag, not a use restriction** | The Open Definition conformance flag (`od_conformant`) documents whether a license meets the Open Definition; it does NOT affect `_has_recorded_obligations` (which only checks the 5 actual use-right flags). A CC-BY-NC-SA 4.0 license is non-conformant BUT has fully recorded obligations and passes the ingest gate with appropriate restrictions |
| D-019-04 | **Non-commercial (NC) is a restriction, not a blocker** | Data under NC terms *can* be ingested and analyzed; the platform logs `"commercial use is not permitted"` as a restriction but does not block ingest. Commercial exploitation (model training, commercial dashboard display) is gated downstream and separately tracked (FAZ 083) |
| D-019-05 | **Export/redistribution checks two layers** | `license_obj.redistribution_allowed` controls the upstream right; `dataset.export_restrictions` controls contractual additional constraints. Both must pass for `export_allowed=True`. Territory restrictions (GDPR, export-control) are recorded as restrictions even when export is otherwise allowed |
| D-019-06 | **Provider verification is a blocker** (`UNVERIFIED` → blocked) | Every provider must be explicitly verified before any dataset linked to it can pass the ingest gate. Unverified providers (SkillCorner, Second Spectrum, Stats Perform, Transfermarkt) are in the seed with `verification=unverified` and no datasets — ingest is blocked by design |
| D-019-07 | **StatsBomb: record the honest ambiguity** | The official distribution ships a custom user agreement (LICENSE.pdf), not a stock CC license. The community labels it CC BY-SA 4.0. The ledger records the license as `statsbomb-open-data-agreement` with `attribution_required=True`, all other flags `None`, and `verification_ref` pointing to FAZ 022 for re-verification of exact commercial/export terms. This is the documented, honest position |

---

## 3. Implementation

### 3.1 Domain (`domain/provenance/`)

- **`entities.py`** — Dataclasses: `License` (9 obligation flags + metadata), `Provider` (verification status, contact), `Dataset` (provider+license binding, JSONB permitted_uses/export_restrictions), `LineageLink` (artifact→dataset binding), `ComplianceProfile` (computed result with `ingest_allowed`, `blockers`, `restrictions`, `export_allowed`).
- **`build_compliance_profile()`** — Pure function: reads live license/provider/dataset rows → checks 5 blocker conditions (provider blocked/unverified, dataset blocked/not-verified, empty attribution, no recorded obligations) → checks restriction conditions (attribution, commercial, share-alike, AI training, export) → returns `ComplianceProfile` with `ingest_allowed = not blockers`.
- **`_has_recorded_obligations()`** — Returns `True` only when at least one of the 5 use-right flags is non-`None` (excludes `open_definition_conformant`).
- Enums: `LicenseFamily`, `ProviderKind`, `VerificationStatus`, `DatasetStatus`, `ArtifactType`.

### 3.2 Application (`application/provenance.py`)

- **`ProvenanceRepository`** (Protocol) — 15 method contract for the persistence layer.
- **`ProvenanceService`** — Use cases: `register_license`/`register_provider`/`register_dataset` (validates referential integrity, returns `DatasetStatus.DRAFT` initially), `verify_provider`/`verify_dataset` (sets `VERIFIED` + `verified_at`), `compliance(dataset_id)` → `ComplianceProfile`, `assert_ingest_allowed(dataset_id)` → raises `IngestBlockedError` if blocked, `link_lineage`/`list_lineage`.

### 3.3 Infrastructure

- **`models.py`** — `LicenseRow`, `ProviderRow`, `DatasetRow`, `LineageRow` (TimestampMixin + ProvenanceMixin, `uuid_pk()`, FK RESTRICT, JSONB server_defaults, proper indexes).
- **`repositories.py`** — `SQLProvenanceRepository`: full CRUD implementation with to-domain converters.
- **`wiring.py`** — `PipelineRoot.provenance(session)` factory method.
- **Migration**: Tables created in `0003_football_reference_data.py` (co-deployed with reference data); server defaults corrected in `420121374128_provenance_server_defaults_faz_019.py`.
- **`seed.py`** — 9 licenses (CC0, CC-BY 4.0, CC-BY-SA 4.0, CC-BY-NC-SA 4.0, ODC-PDDL, ODC-BY, ODbL, Commercial Proprietary, StatsBomb Open Data Agreement) · 5 providers (StatsBomb verified, SkillCorner/Second Spectrum/Stats Perform/Transfermarkt unverified) · 1 dataset (`statsbomb-open-data`, verified, with attribution + permitted_uses + export_restrictions).

### 3.4 API (`api/provenance.py`)

Prefix `/provenance`, tagged `["provenance"]`, auth via `authorize_token` (read) or `require_any_role(ROLE_ADMIN)` (write):

| Method | Path | Description |
|--------|------|-------------|
| GET | `/licenses` | List licenses (paginated) |
| GET | `/providers` | List providers (optional `?verification=` filter) |
| GET | `/datasets` | List datasets (optional `?status=` filter) |
| GET | `/lineage` | List lineage links (optional `?dataset_id=` filter) |
| GET | `/datasets/{id}/compliance` | Compute live compliance profile |
| POST | `/licenses` | Register a license (admin) |
| POST | `/providers` | Register a provider (admin) |
| POST | `/datasets` | Register a dataset (admin) |
| POST | `/datasets/{id}/verify` | Verify a dataset (admin) |
| POST | `/lineage` | Link an artifact to a dataset (admin) |

All writes are audited via `root.audit(session).record()` with actor, entity_type, entity_id, and after-snapshot.

### 3.5 Schemas (`api/schemas.py`)

`LicenseCreateRequest/Response`, `ProviderCreateRequest/Response`, `DatasetCreateRequest/Response`, `VerifyRequest`, `LineageCreateRequest`, `LineageLinkResponse`, `ComplianceProfileResponse`, `ProvenancePageResponse`.

---

## 4. Research

- **R2026-015** (2026-08-06): StatsBomb Open Data licensing (custom user agreement LICENSE.pdf + community CC BY-SA 4.0 label), Creative Commons license family, Open Data Commons (OKF PDDL/BY/ODbL), W3C PROV-O, DCAT v3, CASRAI/DOJ export compliance. Full research summary in `RESEARCH_LOG.md`.

---

## 5. Test Coverage

| Test file | Tests | Type |
|-----------|-------|------|
| `test_provenance_domain.py` | 14 | Unit — entities, compliance builder, lineage, license/provider domain objects |
| `test_provenance_service.py` | 16 | Unit — in-memory FakeProvenanceRepo, register/verify/compliance/lineage/invalid-input edge cases |

**Total: 30 new tests** (all pass, 0 skipped). Full suite: 195 passed + 15 DB-gated skipped.

---

## 6. Security Review

| Door | Constraint |
|------|------------|
| RBAC | Write endpoints require `admin` role (`require_any_role(ROLE_ADMIN)`); read endpoints require authenticated user (`authorize_token`) |
| Tenancy | `TenantContextDep` on writes; audit record includes `tenant_id` |
| Input | Schema validation (Pydantic `min_length`, `max_length`, `Literal` for enums); blank detection (`require_nonblank`) |
| FK integrity | `provider_id`/`license_id` verified via lookup before save → `NotFoundError` on missing references |
| Audit | Every mutation recorded via `root.audit(session).record()` |

---

## 7. Gate Results

```
$ uv run ruff check src --fix  →  All checks passed!
$ uv run mypy                    →  3 errors (pre-existing in competitions/clubs entities, not FAZ 019)
$ uv run pytest                  →  195 passed, 15 skipped
$ uv run alembic check           →  No new upgrade operations detected.
$ uv run python -m scout.infrastructure.db.seed →  success (licenses:9, providers:5, datasets:1)
```

---

## 8. Memory Updates

| Artifact | Change |
|----------|--------|
| `PROJECT_STATE.md` | Updated: current phase to FAZ 019 complete, 20 tables, 195 tests, 59 mypy files |
| `ROADMAP.md` | FAZ 19 marked **done** |
| `REQUIREMENTS_TRACEABILITY.md` | REQ-DATA-002 → implemented (FAZ 019) |
| `RISK_REGISTER.md` | RISK-008 → closed (FAZ 019) |
| `RESEARCH_LOG.md` | R2026-015 entry unchanged (already in place) |
| `CHANGELOG.md` | FAZ 019 entry added |
