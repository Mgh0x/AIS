# REQUIREMENTS_TRACEABILITY

Every requirement is: `[ID] status · owner phase · verification (test/check) · notes`.
Status: `draft → mapped → implemented → verified`. Nothing may be marked
*narratively* implemented; it must have stored verifiable evidence.

## Charter (REQ-CHRT)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-CHRT-001 | Charter, success metrics, glossary published & ratified | implemented | FAZ 001 | `docs/charter.md` AC-01 |
| REQ-CHRT-002 | Deterministic local setup in a single monorepo | verified | FAZ 002/020 | isolated uv install, `uv build`, migration and PostgreSQL test run; Windows uv commands documented |
| REQ-CHRT-003 | Engineering constitution enforceable (lint/CI gate) | verified | FAZ 003/007 | `constitution_check.py` (R1–R6) + `make constitution`; CI runs it on every push/PR (quality-gates workflow) |

## Football domain (REQ-FB)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-FB-001 | All metrics contextual — envelope non-optional | mapped | FAZ 039/040 | envelope invariant tests |
| REQ-FB-002 | Role requirements versioned & club-editable | mapped | FAZ 051 | role CRUD + version bump |
| REQ-FB-003 | Game-state context without subjective over-weighting | mapped | FAZ 045 | weights are config, not code |
| REQ-FB-004 | Minutes reliability + MGU abstention enforced | implemented (foundation) | FAZ 045 | reliability_from_minutes + combine gate |

## Data & provenance (REQ-DATA)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-DATA-001 | Raw tracking data never in OLTP; immutable raw lake | implemented (foundation contract) | FAZ 020/023 | `raw_manifests` migration/domain record with SHA-256, purpose, provider version and immutable flag; object-store enforcement remains FAZ 023 |
| REQ-DATA-002 | Provider/license ledger mandatory | implemented (purpose gate) | FAZ 019/020 | `assert_ingest_allowed(dataset_id, purpose=...)`; purpose-specific unknown/false rights block; raw-manifest registration calls the gate |
| REQ-DATA-003 | Point-in-time joins on all feature computation | pending | FAZ 084 | leakage regression tests |

## Decision engine (REQ-ENG)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-ENG-001 | Every prediction ships full uncertainty contract | implemented (foundation) | FAZ 087 | DecisionScoreResult invariants |
| REQ-ENG-002 | LLM explainer grounded in evidence rows only | implemented (foundation) | FAZ 094 | GuardedEvidenceExplainer tests |

## ML lifecycle (REQ-ML)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-ML-001 | Temporal validation + point-in-time joins | pending | FAZ 084 | rolling-window tests |
| REQ-ML-002 | Calibration + reliability diagrams every model | pending | FAZ 079 | ECE thresholds |

## API (REQ-API)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-API-001 | Versioned REST + OpenAPI | pending | FAZ 031 + API milestones | OpenAPI schema test |

## Security & privacy (REQ-SEC)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-SEC-001 | Tenancy isolation + RBAC; cross-tenant blocked | implemented (membership boundary) | FAZ 014/020 | `tenant_memberships` table; authenticated tenant resolution; unbound tenant returns 403 in real API probe; decisions/audit filters remain data-layer controls |
| REQ-SEC-002 | Audit trail on every mutation/inference | partial | FAZ 015/016/020 | decision/provenance mutation events, SHA-256 chain, advisory-lock ordering, WORM migration; auth/read/export/identity coverage and independent anchor remain open |

## Testing & quality (REQ-TEST)
| ID | Requirement | Status | Owner | Verification |
|----|-------------|--------|-------|--------------|
| REQ-TEST-001 | Golden regression records protect historical outputs | pending | FAZ 030/078 | byte-identical replay |

> Registry grows as later phases map requirements. Each phase report must update
> status and evidence links for rows it touches.
