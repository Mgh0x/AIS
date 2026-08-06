# Domain Map & Bounded Contexts

**FAZ 011** · strategic design (DDD) · research R2026-009 · per `01-architecture.md`.

This document answers one structural question: *what are the boundaries inside
which SCOUT's domain language is unambiguous, and how do those boundaries
interact?* It is the reference for future phases when they decide module
ownership, API contracts, persistence scopes and team-size boundaries — it is
not itself an implementation task.

Every code path cited here exists at the time of writing (FAZ 011); artifacts
that do not exist yet are explicitly marked **future**.

---

## 1. How to read the map

- **Bounded Context (BC)**: a boundary inside which every term has exactly one
  meaning. The same word can mean different things in different BCs (a
  "role" in *Reference Data* is a profile; in *Decision Engine* it is one input
  to a verdict).
- **Context Map**: the set of named relationships between BCs. Each arrow has a
  pattern (R2026-009): `OHS` open host service, `PL` published language,
  `ACL` anticorruption layer, `CF` conformist, `C/S` customer-supplier,
  `SK` shared kernel, `SW` separate ways.
- Arrows point **downstream ← upstream**. Upstream sets the terms the
  downstream must handle; the pattern tells us how much translation downstream
  must do and how much coordination is required.
- **One answer, many models**: the platform answers one question
  (01-architecture.md §1). The decision record is the only contract that
  crosses the *whole* chain; every BC contributes to it through its own model.

---

## 2. Bounded contexts

| # | Bounded Context | Type | Owner of the model | Code home | Status |
|---|-----------------|------|--------------------|-----------|--------|
| BC-1 | Tenancy & Identity | supporting | organization=tenant, users, isolation boundary | `backend/src/scout/features/tenants` (+ `common.tenant`, `SC_TENANT_HEADER`) | now |
| BC-2 | Football Reference Data | support-to-core | competitions, clubs, Role (requirement profile), Role Taxonomy | `backend/src/scout/domain/{clubs,competitions,roles}` | partial (role taxonomy v1: FAZ 46) |
| BC-3 | Metric Intelligence & Baselines | **core** | contextual metric envelope, metric definitions, GameState buckets, DataQualityGrade, MGU reliability, percentiles, opponent/league strength | `backend/src/scout/domain/metrics` | now |
| BC-4 | Player Intelligence | core | player identity resolution, rolling windows, DNA, similarity, recommendable profiles | `backend/src/scout/domain/players` (identity landed FAZ 018; DNA/similarity: FAZ 48–52) | now (identity layer) |
| BC-5 | Recruitment Decision Engine | **core** | verdicts, DecisionStatus, EvidenceItem, DecisionScoreResult, decision record lifecycle | `backend/src/scout/domain/decisions`, `backend/src/scout/application/decisions`, `application/ports.py`, `application/ml_ports.py` | now |
| BC-6 | Scouting & Case Management | supporting | scout observations, shortlists, recruitment cases, decision memos, negotiation state | **future**: FAZ 61–80 | future |
| BC-7 | Data Ingestion & Raw Lake | supporting | source contracts, canonical event schema, raw lake layout, dataset versions, provenance/licensing ledger | **future**: FAZ 21–30, FAZ 19 | future |
| BC-8 | Model Engineering | supporting | training datasets, calibrated models, feature store, registry records (model/training version) | `backend/src/scout/infrastructure/ml` (+ MLflow `SC_MODEL_REGISTRY_URI`) | partial |
| BC-9 | Explainability | supporting | grounded rationale over evidence rows **only** (never computes; charter E7, REQ-ENG-002) | `backend/src/scout/infrastructure/llm` | now |

Platform/generic subsystems (not BCs — no domain model of their own, `SW` where
possible, shared-kernel hygiene only): Observability (`infrastructure/observability`,
FAZ 10), Authentication (FAZ 13), Authorization/RBAC/ABAC (FAZ 14), Audit Logging
(FAZ 15).

---

## 3. Context map

Arrows point from **upstream to downstream**; the label is the integration
pattern chosen for that relationship. The full relationship table (§4) is
authoritative — this diagram shows the flow shape.

```
  Upstream ──pattern──► Downstream   (flow runs left → right / top → bottom)

  external providers (StatsBomb, Wyscout…) ──CF+ACL (provider adapters)──► [BC-7]
  [BC-7] Data Ingestion & Raw Lake ──PL (canonical event schema)──► [BC-3]
  [BC-2] Football Reference Data ──OHS/PL (versioned)──► [BC-3]  (also → BC-4/5/6)
  [BC-3] Metric Intelligence & Baselines ──PL (metric contract)──► [BC-4]  (also → BC-5)
  [BC-4] Player Intelligence ──PL (player profile contract)──► [BC-5]  (also → BC-6)
  [BC-8] Model Engineering ──C/S (prediction contract, D7)──► [BC-5]
  [BC-5] Recruitment Decision Engine (core) ──OHS (decision record)──► [BC-6]
  [BC-5] ──OHS/PL (record + evidence rows)──► [BC-9]
  [BC-6] ⇄ PL (human scouting evidence rows, charter E5) ⇄ [BC-5]
  [BC-1] Tenancy & Identity ──OHS (tenant scope / SC_TENANT_HEADER)──► every BC
  [scout.shared] + [scout.common] ──SK (typed ids · config · errors · logging)──► every BC
```

Flow shape: `providers → BC-7 → BC-3 → BC-5 → BC-6/BC-9` is the main chain;
BC-2, BC-4 and BC-8 feed it as upstream suppliers; BC-1 and the shared kernel
serve every context. Observability/AuthN/AuthZ/Audit are generic subsystems
(`SW`) with no domain model of their own.

---

## 4. Relationship detail

| Pair | Pattern | Meaning and constraint |
|------|---------|------------------------|
| BC-1 → all | `OHS` | Tenancy exposes a stable tenant context contract (isolated context / `SC_TENANT_HEADER`); consumers never reach inside BC-1's model. Isolation proof lands FAZ 12/14 (REQ-SEC-001). |
| BC-7 → BC-3 | `PL` (canonical event schema) + `ACL` per provider | Raw data is translated **into** the metric model at the boundary (BC-7 upstream). Provider vocabulary (e.g. StatsBomb event names) must never appear in `domain/metrics` — the adapter is the ACL (per 01-architecture D1/D4). |
| BC-2 → BC-3/4/5/6 | `OHS` + `PL` | Reference data (competitions, clubs, **Role requirement profiles**) is read-only to downstream; versioned API; downstream keeps its own references (ids), not copies. Role taxonomy v1 in FAZ 46. |
| BC-3 → BC-4/5 | `PL` (metric contract) | The contextual envelope + reliability/certainty contract (MGU, DataQualityGrade) is the shared currency downstream contexts trust; changing the envelope is a breaking contract change coordinated across owners (REQ-FB-001). |
| BC-4 → BC-5/6 | `PL` (player profile contract) | Player Intelligence emits player profiles (DNA/similarity/role fit) that the decision engine consumes as one evidence class; not raw averages. |
| BC-8 → BC-5 | `C/S` (prediction contract) | Model Engineering supplies calibrated `P(success)` + feature importance under a versioned contract (01-architecture D7: prediction, CI, evidence, feature importance, model/training version, data quality). The decision engine is the customer; the contract is jointly planned and version-pinned. |
| BC-5 → BC-6 | `OHS` (decision record) | Decision Engine publishes decision records (verdict, score, CI, versions, evidence) as its public artifact; case management consumes them and adds human workflow on top (anything not in the record is not an answer). |
| BC-5 → BC-9 | `OHS`/`PL` (evidence + record) | Explainability consumes *verified decision records and evidence rows only*; it is strictly downstream and never upstream-computes numbers (charter E7, D8, REQ-ENG-002). |
| BC-6 ⇄ BC-5 | `PL` (evidence rows) | Human scouting evidence (BC-6) contributes evidence rows to decisions as **supporting evidence, distinct from model output** (charter E5) — a bidirectional but contract-shaped exchange; never an inner-object leak. |
| BC-1..9 ⊃ shared | `SK` (minimal) | `scout.shared` (typed ids, `SourceVersion`, value objects) and `scout.common` (config, errors, logging, tenant) form a small, coordinated shared kernel. It is kept tiny on purpose (ADR-007 persistence hygiene; R2026-009: an overgrown SK is a distributed monolith). |
| BC-3/4/5 vs Observability | `SW` | Observability is a generic subsystem with its own (low-cardinality, R2026-007) model; no domain class depends on it. |

---

## 5. Integrity rules derived from the map

1. **No shared database across BCs** (ADR-007). Each BC owns its tables; any
   cross-BC read goes through a published contract, never a direct table join.
   The single exception is the canonical **decision record**, which is
   append-only and owned by BC-5.
2. **The contextual envelope is the core-differentiating invariant** (BC-3):
   "never evaluate players using averages" (envelope.py). Any BC that evaluates
   a player must receive the envelope contract, not a bare number.
3. **Translation lives at the boundary.** Domain code in BC-2/3/5 imports no
   provider serde, no ORM, no ML, no HTTP (01-architecture D3). Adapters
   (`infrastructure/*`) are the ACLs/conformists.
4. **Verdict language belongs to BC-5 only.** `VERDICT`/`DecisionStatus`/
   `EvidenceItem` (decisions/entities.py) are not re-modeled in downstream BCs;
   downstream consumes the record contract.
5. **Tenant isolation is a property of every BC**; every cross-BC contract is
   tenant-scoped at its boundary (BC-1), and isolation is proven by test at
   FAZ 12/14, not asserted by prose.
6. **Raw data is immutable and versioned** (charter E10, REQ-DATA-001); BC-7
   versioning feeds every downstream contract's point-in-time guarantee
   (REQ-ML-001, FAZ 84).
7. **No future information**: all cross-BC joins honor point-in-time (charter
   E6); a BC cannot read data dated after its decision date.

---

## 6. Code → context mapping (verifiable now)

| Code path | BC |
|-----------|----|
| `backend/src/scout/features/tenants/*` | BC-1 |
| `backend/src/scout/common/tenant.py`, `SC_TENANT_HEADER` | BC-1 (shared kernel, tenant context) |
| `backend/src/scout/domain/clubs/entities.py` | BC-2 |
| `backend/src/scout/domain/competitions/entities.py` | BC-2 |
| `backend/src/scout/domain/roles/entities.py` | BC-2 |
| `backend/src/scout/domain/metrics/{envelope,definitions}.py` | BC-3 |
| `backend/src/scout/domain/players/*` | BC-4 (identity layer, FAZ 018) |
| `backend/src/scout/application/players/service.py` | BC-4 (identity use-cases, FAZ 018) |
| `backend/src/scout/domain/decisions/entities.py` | BC-5 |
| `backend/src/scout/application/decisions/{service,pipeline}.py` | BC-5 |
| `backend/src/scout/application/ports.py` | BC-5 boundary (repository ports) |
| `backend/src/scout/application/ml_ports.py` | BC-5 ⇄ BC-8 contract (ProbabilityModel, RulesScorer, Explainer) |
| `backend/src/scout/infrastructure/ml/*` | BC-8 |
| `backend/src/scout/infrastructure/llm/explainer.py` | BC-9 |
| `backend/src/scout/infrastructure/db/*` | persistence adapters for BC-1/2/3/5 |
| `backend/src/scout/infrastructure/observability/*` | platform subsystem (`SW`) |
| `backend/src/scout/shared/*` | shared kernel (typed ids, `SourceVersion`, value objects) |
| `backend/src/scout/common/{config,errors,logging}/*` | shared kernel + platform |

Not yet present (mapped for future milestones): `domain/players` (BC-4, FAZ 41+),
scouting/case modules (BC-6, FAZ 61+), raw-lake/ingestion modules (BC-7, FAZ 21+).

---

## 7. Decisions this map makes explicit for later phases

- **FAZ 12** (tenancy incorporation) must keep BC-1 a pure upstream: tenant
  context flows in via the header/context contract; no BC reaches back.
- **FAZ 19** (provenance/licensing) builds BC-7's ledger as an upstream contract,
  not a bolt-on; decision records carry provenance ids it supplies.
- **FAZ 24–38** (canonical schema + baselines) implement BC-7→BC-3 `PL` and
  the envelope-based baselines; BC-3's contract freeze precedes consumption by
  BC-4/5.
- **FAZ 41–52** (feature store + DNA) implement BC-4 strictly downstream of
  BC-3, consuming the metric contract — never raw tables.
- **FAZ 61–80** (scouting/case) consume the decision-record `OHS` and feed
  evidence rows back only through the `PL` contract (BC-5 ⇄ BC-6).
- **Deployment note**: with nine BCs but one team, the current monorepo +
  modular boundaries are the right shape (R2026-009: microservice cuts *align*
  with BCs, they do not force one). FAZ 12 dual-session unification
  (ADR-008) stays a persistence-mechanics decision, independent of these
  domain boundaries.
- The scouting-evidence field in `EvidenceItem` (`source`) and the
  `data_quality` grades (BC-3) are already the mechanism that keeps human
  evidence *distinct from* model output; BC-6 must preserve that separation.