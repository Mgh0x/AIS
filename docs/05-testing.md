# 05 — Testing strategy

## 1. Quadrant per feature

| Type | Scope | Tooling |
|------|-------|---------|
| **Unit** | domain logic: roles, metric envelope, rules-check math, confidence/CI widening, verdict thresholds | pytest, fast, zero I/O (pure Python domain) |
| **Integration** | repositories ↔ real PostgreSQL; API route → full decision pipeline on seeded fixtures | pytest + Postgres (docker-compose), skipped headless when `DATABASE_URL` absent |
| **Regression** | **golden decision records**: pinned inputs/versions → pinned outputs | snapshot JSON fixture per model/metric version |
| **Performance** | decision endpoint latency; metric slice query; **N+1 query-count guards** | pytest + `sqlalchemy` event counting / locust later |

## 2. What the golden records protect

Any change to a league-strength methodology, a metric definition, a rule
weight, or a model artifact must keep historical decision records stable.
Golden snapshots assert: same inputs + same versions + same code ⇒
**identical** verdict, score, confidence, CI, and evidence. This is the
UEFA-audit guarantee — silent re-derived numbers are a release blocker.

## 3. Domain invariants (property-style, always run)

- `0 <= confidence <= 1`; `0 <= prob`; `ci_low <= prob <= ci_high`.
- Confidence/CI monotone: fewer minutes, worse data quality ⇒ wider CI,
  never narrower.
- Percentiles are consistent with stored norm distributions.
- Role-fit direction respected: `higher_is_better` requirement raises
  score as value rises.
- `INSUFFICIENT_DATA` whenever `minutes < MGU` regardless of score.

## 4. Security / API tests

- Auth: JWT expiry, tamper; RBAC denial (scout cannot read another
  club's decisions).
- Validation: malformed payloads → `VALIDATION_ERROR`; unknown filter
  keys rejected.
- Rate-limit headers present; audit event written for every mutation.

## 5. CI posture

- `pytest -m "not integration"` after every commit (headless-safe).
- Integration + regression suites on merge/PR when Postgres is present.
- Test DB seeded from `infrastructure/db/seed.py`, deterministic UUIDs.