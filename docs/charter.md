# SCOUT — Project Charter

> **Version**: 0.1 · **Status**: ratified (FAZ 001) · **Date**: 2026-08-04
> **Owner**: Lead Engineering & Football Analytics Team · **Reviewer**: product + domain leads
> This is the governing document for all 100 phases. Changes require a charter
> amendment recorded in `CHANGELOG.md` and re-ratification.

## 1. One-line mission

Build the best-in-class **AI-powered Football Recruitment Operating System**
whose only question is:

> **Should Club X sign Player Y for Role Z, at this cost, under these
> sporting and financial constraints?**

Everything else in the product serves this decision.

## 2. What we build (and what we are not)

We are **not** SofaScore, Transfermarkt, Wyscout, or an FBref clone. We do not
pursue feature-parity with score platforms; we pursue **decision-grade,
auditable, reproducible recruitment intelligence**.

Derivative decision questions (answered software-first, all carrying
uncertainty):

| Tier | Question | Owning subsystem (later phases) |
|------|----------|----------------------------------|
| Filter | Who are the plausible fits for Role Z in competition L, within budget B? | Shortlisting (FAZ 054), Search (FAZ 092) |
| Evaluate | How does Player Y compare to Role Z requirement profile, fairly, in context? | Player DNA (048), Comparison (057), Tactical compatibility (052) |
| Decide | Sign or not, at what fair value, with what risk and confidence? | Decision pipeline (foundation in place), Fair value (074), Risk card (072) |
| Verify | Was the model right? (post-transition audit) | Backtesting (078), monitoring (088) |

## 3. Target users

| Persona | Need |
|---------|------|
| Technical / Sporting Director | Final sign/reject decision backed by audit trail and risk profile |
| Head of Recruitment / Chief Scout | Longlist→shortlist workflow, evidence-based comparison, case management |
| Analyst / Data Scientist | Reproducible metrics, feature/model versions, abstention, calibration |
| Scout | Capture observations + clips that live **next to** the data, never drift |

Every output is served to **professional football organisations**. There is no
consumer/gaming/betting surface in scope.

## 4. In scope / out of scope (boundary)

| In scope (v1 milestones) | Out of scope (explicit non-goals) |
|--------------------------|-----------------------------------|
| Game-state, role-, opponent/league-contextualised metrics | Live scores, consumer score platforms |
| Hybrid decision engine (deterministic rules + calibrated model + guarded LLM explainer) | Betting odds / gambling products |
| Decision records with full uncertainty + evidence + version contracts | Injury diagnosis / athlete health prediction |
| Role taxonomy + requirement templates (club-owned, versioned) | Fantasy football / gaming features |
| Player, club, competition reference data + provenance/licensing ledger | Public "transfer gossip" feeds |
| Transfer evaluation: outcome definitions, fair-value ranges, risk cards | Reproducing raw video-platform UX (Wyscout-like) |
| Team/Squad complementarity + portfolio optimisation | Without explicit consent/licenses: scraping private platforms |
| Multitenant clubs/agencies with RBAC + audit | Serving individual players with athlete-specific claims |

## 5. Success metrics (measurable; targets ratified in FAZ 001)

| ID | Metric | Definition | Target |
|----|--------|-----------|--------|
| SM-01 | Calibration error | Expected Calibration Error of probability outputs | ECE < 0.05 on held-out cohorts |
| SM-02 | Abstention correctness | % of abstentions (`INSUFFICIENT_DATA`/`MONITOR`) that are genuinely low-evidence | > 80% |
| SM-03 | Evidence coverage | % of decisions with ≥1 evidence row linked to a versioned metric | 100% (hard) |
| SM-04 | Verdict hit-rate | Decision quality at declared horizon (post-transfer outcome) | base rate + margin defined at FAZ 068 |
| SM-05 | Reproducibility | % of golden records replayable byte-identical | 100% (hard) |
| SM-06 | Latency | p95 decision creation latency | < 2 s |
| SM-07 | Downward-drift for confidence | No widening of CI when reliability improves, no narrowing when it degrades | 0 violations (hard) |
| SM-08 | Tenancy isolation | Cross-tenant access attempts blocked | 100% (hard) |
| SM-09 | Scout workflow efficiency | Analyst time from candidate to evidence-backed shortlist | −40% vs baseline |
| SM-10 | Truthfulness of explanation | LLM prose numbers all traceable to evidence rows | 100% (hard) |

Hard targets (marked) are **quality gates**; soft targets are directional and
re-measured each audit.

## 6. Ethical, legal and methodological limits (binding)

1. **Separate, never conflate**: observed performance, underlying performance,
   role fit, tactical compatibility, squad complementarity, transferability,
   future projection, economic value, transfer risk, data confidence.
2. **Every claim links evidence, population, date, role, version, uncertainty.**
3. **Abstain when evidence is insufficient** — a confident guess is a defect.
4. **Never diagnose health or infer private traits** (FAZ 071 boundary).
5. **Never fabricate** data, sources, metrics, or results; human scouting
   evidence remains distinct from model output.
6. **No future information**: point-in-time joins only (FAZ 084).
7. **LLMs explain verified structured outputs only** — they never compute
   numbers (FAZ 094).
8. **Licensing compliance**: every provider/dataset has a permitted-use and
   attribution record (FAZ 019); violation is a release blocker.
9. **Tenant data isolation and least-privilege** enforced by design.
10. **Raw data immutable; derivations reproducible** — description of these
    guarantees is in `ARCHITECTURE.md`.

## 7. Glossary (v0.1 — extended in FAZ 003 Constitution and FAZ 011 Domain Map)

| Term | Definition |
|------|-----------|
| **Role (Z)** | A versioned, weighted profile of metric requirements a club needs filled — a tactical/demand model, not a position label |
| **Contextual metric** | A metric value carrying opponent quality, league strength, game state, minute reliability, confidence, evidence, feature importance, data quality |
| **MGU** | Minimum Games Underpinning — the minutes threshold beneath which reliability is capped and abstention is triggered |
| **Decision record** | The auditable artefact: verdict, score, probability, CI, components, versions, evidence, data quality, rationale |
| **Verdict** | `RECOMMENDED` / `MONITOR` / `AVOID` / `INSUFFICIENT_DATA` |
| **Evidence** | A single versioned metric row referenced by a decision, with percentile, contribution, provenance |
| **Calibration** | How well predicted probabilities match observed frequencies |
| **Transferability** | Expected change in a player's effectiveness crossing leagues/teams/roles (distinct from observed quality) |
| **Abstention** | Deliberate no-decision output when evidence/certainty is insufficient |
| **Point-in-time** | Guarantee that any computation uses only information available at its date |
| **Golden record** | A pinned input×version×code snapshot with byte-identical expected output |
| **Bounded context (FAZ 011)** | The boundary inside which a term has exactly one meaning; SCOUT's contexts and their relationships are in `docs/domain-map.md` |
| **Context map (FAZ 011)** | The named relationships between bounded contexts (open host service, published language, anticorruption layer, conformist, customer-supplier, shared kernel, separate ways) |
| **Core domain (FAZ 011)** | The part of the system that delivers the differentiator: Metric Intelligence & Baselines (BC-3) and the Recruitment Decision Engine (BC-5) |
| **Published language (FAZ 011)** | A versioned, documented contract between contexts (schema/API) that downstream consumes without seeing upstream internals |
| **Anticorruption layer (FAZ 011)** | The boundary translation that keeps a provider or legacy model from leaking its vocabulary into a domain model |
| **Shared kernel (FAZ 011)** | The small, coordinated subset shared across contexts (`scout.shared` / `scout.common`, typed ids, config, errors, logging); kept tiny by ADR-007 |
| **Tenant (FAZ 011)** | An isolated organization (a club) that owns its data scope; isolation context flows to every context at its boundary (REQ-SEC-001) |
| **Raw lake (FAZ 011)** | Immutable, versioned raw data store (MinIO/Parquet) — never OLTP; the source of all derived data (REQ-DATA-001) |
| **Canonical event schema (FAZ 011)** | The published-language contract for processed football events between ingestion (BC-7) and metric intelligence (BC-3) |
| **Model registry record (FAZ 011)** | A pinned model/training/data version used by the decision engine under the prediction contract (01-architecture D7) |
| **Scouting observation (FAZ 011)** | Human-collected evidence distinct from model output; feeding decisions only as supporting evidence rows (charter E5) |

## 8. Requirement ID registry (grows via REQUIREMENTS_TRACEABILITY.md)

| Prefix | Category |
|--------|----------|
| REQ-CHRT | Charter & product boundary |
| REQ-FB | Football domain & metrics |
| REQ-DATA | Data, ingestion, provenance, reference data |
| REQ-ENG | Decision engine (rules + model + LLM) |
| REQ-ML | Training, validation, calibration, monitoring |
| REQ-API | Public/back-office APIs |
| REQ-SEC | Security, tenancy, privacy, audit |
| REQ-TEST | Testing & quality gates |
| REQ-OPS | Observability, performance, DR, release |

Starter set (tracked now, acceptance owned by the listed phase):

| ID | Requirement | Owned by |
|----|-------------|----------|
| REQ-CHRT-001 | Charter, success metrics, glossary published and ratified | FAZ 001 |
| REQ-CHRT-002 | Monorepo with deterministic local setup | FAZ 002 |
| REQ-CHRT-003 | Engineering constitution enforceable | FAZ 003 |
| REQ-FB-001 | All metrics contextual (envelope non-optional) | FAZ 039/040 |
| REQ-FB-002 | Role requirements versioned & club-editable | FAZ 051 |
| REQ-DATA-001 | Raw tracking data never in OLTP; immutable raw lake | FAZ 023 |
| REQ-DATA-002 | Provider licensing ledger mandatory | FAZ 019 |
| REQ-ENG-001 | Every prediction ships full uncertainty contract | FAZ 087 |
| REQ-ENG-002 | LLM explainer grounded in evidence rows only | FAZ 094 |
| REQ-ML-001 | Temporal validation + point-in-time joins mandatory | FAZ 084 |
| REQ-ML-002 | Calibration + reliability diagrams on every model | FAZ 079 |
| REQ-API-001 | Versioned REST APIs with OpenAPI | FAZ 031 + API milestones |
| REQ-SEC-001 | Tenancy isolation + RBAC prove cross-tenant blocked | FAZ 014 |
| REQ-TEST-001 | Golden regression records protect historical outputs | FAZ 030/078 |

## 9. Acceptance criteria — FAZ 001

- AC-01: `docs/charter.md` exists, is ratified (version/status/date), and records
  users, decision questions, non-goals, success metrics, ethical limits, glossary, requirement IDs.
- AC-02: Repository memory files created (PROJECT_STATE, ROADMAP,
  REQUIREMENTS_TRACEABILITY, ENGINEERING_CONSTITUTION v0.1, RISK_REGISTER,
  SECURITY v0.1, CHANGELOG, DECISIONS/ADR-001, ARCHITECTURE, DATA_SOURCES, DATA_DICTIONARY,
  MODEL_REGISTRY, RESEARCH_LOG).
- AC-03: Real web research performed and cited in `RESEARCH_LOG.md`
  (browsing verified; no research pretended).
- AC-04: Existing validated work (decision foundation `src/scout`, monorepo
  scaffold `backend/src/scout`, `docs/01-06`) inspucted and preserved; the
  `src/` vs `backend/` layout conflict is documented as an open risk
  (RISK-001) to resolve in FAZ 002.
- AC-05: Quality gates pass: imports verified for both trees; no fabricated
  claims; no placeholders.

## 10. Approval

Ratified by the Lead Engineering Team. Amendments require a charter change
record + re-run of AC-01..AC-05. Marked with `CHARTER-AMEND-<n>` in CHANGELOG.