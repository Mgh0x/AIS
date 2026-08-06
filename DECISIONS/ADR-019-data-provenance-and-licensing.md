# ADR-019: Data provenance and licensing ledger

- **Status**: accepted · **Date**: 2026-08-06 · **Decision makers**: engineering, data and legal leads
- **Relates**: FAZ 019, REQ-DATA-002, RISK-008 · **Supersedes**: —

## Context

Football datasets carry provider-specific permissions, attribution, export and
model-training obligations. A verified source is not automatically authorized
for every downstream use.

## Decision

Licenses, providers, datasets and artifacts are recorded in a queryable ledger.
Every ingestion or downstream use requests an explicit purpose. Unknown or
prohibited rights fail closed for that purpose. Raw manifests record the
authorized dataset, provider version, content hash, acquisition time and
immutable object key before canonical processing.

## Consequences

(+) Provider terms and derivation lineage can be replayed and audited.
(+) Custom agreements remain unknown until verified rather than being guessed.
(-) Provider adapters must carry legal evidence and cannot bypass the gate.

## Alternatives rejected

- A single `licensed=true` flag: it cannot express purpose-specific rights.
- Provenance only in code comments: it cannot protect or replay stored data.
