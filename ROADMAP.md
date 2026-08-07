# ROADMAP — 100-Phase Delivery Plan

Phase protocol is binding: INSPECT → RESEARCH → PLAN → IMPLEMENT → VALIDATE →
SELF-REVIEW → REPORT (`docs/phases/PHASE-XXX.md`) → update memory → stop.
A phase is done when its report exists **and** its acceptance criteria are
independently verified. Audits (20/40/60/80/100) are mandatory checkpoints that
block continuation on any critical/high finding.

Legend: `[done] [in-progress] [blocked] [pending] [next]`

## Foundation (01–20)
| # | Phase | Status |
|---|-------|--------|
| 01 | Project Charter & Success Criteria | done |
| 02 | Repository & Monorepo Foundation | **done** |
| 03 | Engineering Constitution | **done** |
| 04 | Architecture Decision Records | **done** |
| 05 | Threat Model & Data Classification | **done** |
| 06 | Developer Experience & Toolchain | **done** |
| 07 | CI Quality Gates | **done** |
| 08 | Local Infrastructure (PG, Redis, object storage, MLflow, observability) | **done** |
| 09 | Configuration Management | **done** |
| 10 | Observability Foundation | **done** |
| 11 | Domain Map & Bounded Contexts | **done** |
| 12 | Identity, Organizations & Tenancy | **done** |
| 13 | Authentication & Session Security | **done** |
| 14 | Authorization & RBAC/ABAC | **done** |
| 15 | Audit Logging | **done** — `features/audit`: append-only, per-tenant SHA-256 chain, `verify_chain`, admin-only read API (REQ-SEC-002) |
| 16 | Database Conventions | **done** — async Alembic chain with reviewed migrations, WORM triggers, named checks and drift gate |
| 17 | Football Reference Data | **done** — countries, federations, positions, venues, seasons, stages, provider IDs; migration `0003`/`2907e740f4ad`; reference ORM models + repos + seed |
| 18 | Player Identity Resolution | **done with remediation** — aliases, namespace mappings, memberships, field confidence and review-only duplicate matching; dependent repoint and cycle guards added in FAZ 020 |
| 19 | Data Provenance & Licensing | **done with remediation** — ledger, purpose-aware compliance, platform-admin governance routes and raw manifest contract; legal/provider adapter validation remains blocked until the ingestion contract (FAZ 021) and adapters (FAZ 022-023) |
| 20 | Foundation Audit I | **done with remediation** — independent audits (GPT-5.6 + Claude) closed: tenant membership, purpose-aware licensing, deterministic registry, WORM+role separation, CI scans, migration drift gate, initial git commit (0751d08). Residual scope items (canonical grain, adapters, fake-route tests) are now FAZ 021+ work |
| 20.1 | Final Reconciliation & CI Validation | **done** — reconciled stale docs (README/PROJECT_STATE migration-head claims, rate-limiter misrepresentation in SECURITY.md/THREAT_MODEL.md), verified hosted GitHub Actions live (was failing 3/4 jobs — Gitleaks false-positive, Trivy unfixed-CVE noise, pip-audit local-package issue — all fixed and re-verified), resolved the Phase 20/21 P0 circularity by delivering the required design contracts (ADR-021 canonical event/appearance grain, ADR-022 point-in-time/temporal-leakage rules, `ingestion_ports.py` provider-adapter Protocol) without implementing Phase 21 features. See `docs/audits/PHASE-020-1-FINAL-GATE.md` for the explicit GO/NO-GO |

## Data & metrics (21–40)
| # | Phase | Status |
|---|-------|--------|
| 21 | Open Data Ingestion Contract | **done** — researched license-checked open-data candidates (R2026-021: StatsBomb Open Data = custom user agreement; commercial/export axes fail-closed; Wyscout = CC BY 4.0; OpenLigaDB rejected for no explicit license); built the ingestion boundary around the FAZ 020.1 contracts: pure domain state machine + run ledger + capability register with zero-vs-unknown semantics, `IngestionService` (the only sanctioned path to `register_raw_manifest`), concrete `LocalArtifactAdapter` implementing `ingestion_ports.ProviderAdapterPort`, dev raw-artifact store, additive migration `0015` (`ingestion_runs`, `dataset_capabilities`); E2E proof of one raw payload through the existing licensing gate + WORM manifest with a real SHA-256, over real PostgreSQL. 326 tests, 84.39% branch coverage (≥82), ruff/mypy/constitution/alembic-check clean. Report: `docs/phases/PHASE-021.md` |
| 22 | StatsBomb Open Data Adapter | pending — real network adapter through the FAZ 021 contract; canonical event/appearance grain (ADR-021); per-competition capability counts |
| 23 | Raw Data Lake Layout | pending — object-store layout, immutable manifests, provenance replay |

> Phases 24–40 listed below; each begins only when its predecessor's report
> exists and its acceptance criteria are independently verified.

24 Canonical Event Schema · 25 Coordinate & Time Normalization · 26 Lineups,
Minutes & Availability · 27 Possession Reconstruction · 28 Data Quality
Framework · 29 Ingestion Orchestration · 30 Dataset Versioning · 31 Event
Query APIs · 32 Data Explorer UI · 33 Pitch Visualization Components ·
34 xG Baseline · 35 xA & Shot Creation · 36 xT Baseline · 37 VAEP/SPADL Integration ·
38 Unified Action Value Interface · 39 Contextual Normalization · **40 Data & Metrics Audit II**.

## Player & intelligence (41–60)
41 Feature Store Contract · 42 Player Rolling Windows · 43 Opponent Strength Model ·
44 Competition Strength Framework · 45 Game-State Context · 46 Role Taxonomy v1 ·
47 Role Classification Baseline · 48 Player DNA v1 · 49 Player Similarity v1 ·
50 Team DNA v1 · 51 Role Requirement Templates · 52 Tactical Compatibility v1 ·
53 Squad Complementarity v1 · 54 Shortlisting Engine v1 · 55 Explainability Layer v1 ·
56 Player Profile Product · 57 Player Comparison Product · 58 Team & Role Workspace ·
59 Shortlist Workspace · **60 Recruitment MVP Audit III**.

## Transfer intelligence (61–80)
61 Scout Observation Schema · 62 Scout Workflow Product · 63 Human Evidence
Aggregation · 64 Recruitment Case Management · 65 Decision Memo Generator ·
66 Report & PDF System · 67 Historical Transfer Dataset · 68 Transfer Outcome
Definitions · 69 League Translation Baseline · 70 Future Projection Baseline ·
71 Availability & Injury Boundary · 72 Transfer Risk Card v1 · 73 Market Value
Research Contract · 74 Fair Value Baseline · 75 Hidden Gem Engine v1 ·
76 Budget & Portfolio Optimization · 77 Scenario Projection v1 ·
78 Backtesting Framework · 79 Probability Calibration · **80 Recruitment Intelligence Audit IV**.

## ML platform & delivery (81–100)
81 MLflow Tracking Foundation · 82 Model Registry & Promotion · 83 Training
Pipeline Architecture · 84 Temporal Validation Standards · 85 Model & Dataset
Cards · 86 Feature Importance & Explanations · 87 Uncertainty & Abstention Engine ·
88 Model Monitoring · 89 Champion–Challenger Workflow · 90 Inference Service ·
91 Job Processing Platform · 92 Search Infrastructure · 93 Natural Language Query
Layer · 94 LLM Grounded Reporting · 95 Frontend Design System · 96 Performance
Engineering · 97 Security Hardening · 98 Privacy, Retention & Export ·
99 Backup & Disaster Recovery · **100 Platform Audit V**.

### Gate rule
At each checkpoint audit, if any critical/high finding remains open, the next
phase is **blocked**. Current gate: FAZ 020.1 closure complete (see
`docs/audits/PHASE-020-1-FINAL-GATE.md` for the full evidence and the
explicit GO/NO-GO verdict — this line is intentionally not a substitute for
reading that document, since a one-line summary is exactly the kind of claim
that goes stale). Phase 21 is **complete** (report `docs/phases/PHASE-021.md`);
next: FAZ 022 (StatsBomb adapter).
