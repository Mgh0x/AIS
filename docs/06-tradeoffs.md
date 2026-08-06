# 06 — Tradeoffs

Every decision below is conscious; none is invisible magic.

## 1. Postgres-only today, analytics store tomorrow
- **Why**: the first milestone's volume (curated features + decisions) fits Postgres with the right indexes; one store is simpler and safer for transactions/audit.
- **Cost**: raw tracking + WM-agnostic metric scans at 10M-player scale need a columnar engine later.
- **Bridge**: raw tracking is *never* written to Postgres — adapters will land it in Parquet/object storage behind the same port, keeping the pivot cheap.

## 2. Hybrid rules + calibrated GLM (not deep ML first)
- **Why**: deterministic rules guarantee explainability and hard constraints; calibrated GLM is interpretable by construction and trivially versioned.
- **Cost**: raw predictive ceiling lower today than a boosted-tree/embedding model.
- **Bridge**: `ProbabilityModel` is a port — swap artifacts without touching the pipeline.

## 3. Normalized metrics over arrays/JSON
- **Why**: queryable context (opponent quality, game state, role) and versioning; no semi-structured traps.
- **Cost**: more rows, heavier writes; mitigated by batch ingest and the metrics store split.

## 4. Synchronous decision path
- **Why**: a decision is bounded, latency-tolerant, cacheable work; a sync use-case is far easier to reason about and audit than a fan-out job.
- **Cost**: heavy concurrent bursts need caching/rate limiting; async is reserved for ingestion/re-baseline jobs.

## 5. LLM as a strict explainer
- **Why**: hallucination on player numbers is reputation-catastrophic; the audit contract must hold without any LLM in the loop.
- **Cost**: explanations are less "creative"; we accept that by design — scouting reports are not fiction.

## 6. Version pinning everywhere
- **Why**: 50 years of data + 500 competitions ⇒ baselines and definitions change; unpinned derivations would be unprovable.
- **Cost**: every baseline change triggers a re-baseline job + golden regression review. This is the price of reproducibility, and we pay it.

## 7. Purity of the domain layer
- **Why**: football rules (role requirements, reliability, confidence) are the most fragile code; keeping them I/O-free makes them independently testable and portable.
- **Cost**: a little ceremony (ports/adapters). Worth it for a system under audit.

## Future scalability checklist
- 10M players: metrics read from analytics store; identity/decision OLTP sharded by club or region; writes batched.
- 500 competitions: league-strength baselines versioned + cached; per-competition recalibration jobs partitioned.
- 1000 clubs: multi-tenant on `club_id` scoping enforced in repositories (no cross-tenant SQL); RBAC at row level.
- UEFA audit: golden records + registry replay + audit_events make every prediction re-derivable byte-for-byte.