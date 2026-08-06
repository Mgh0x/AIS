# SCOUT Backend — Specific Review Checklist

This checklist is derived from the actual issues found in the SCOUT codebase.
Use it alongside the general CODE_REVIEW_PROMPT.md for project-specific review.

---

## Architecture Review

- [ ] Clean Architecture layer boundaries enforced (domain → application → infrastructure)
- [ ] No circular dependencies between features
- [ ] Ports use consistent abstraction pattern (Protocol OR ABC, not both)
- [ ] Domain entities have no infrastructure imports
- [ ] Composition root (wiring.py) is the only place that knows all implementations

## Async Patterns

- [ ] No `await` inside loops — use `asyncio.gather()` for independent calls
- [ ] Session-per-request pattern (ADR-012) followed consistently
- [ ] No global mutable state shared between requests without locking
- [ ] Health probes run concurrently, not sequentially

## Security Checklist

- [ ] JWT: algorithm pinned on verify (never read from header)
- [ ] JWT: all required claims validated (exp, iat, nbf, sub, jti, iss, aud)
- [ ] Rate limiter is atomic or backed by Redis
- [ ] Rate limiter applies to authenticated endpoints (per-user)
- [ ] No secrets in source code (including seed data)
- [ ] CORS middleware configured and enabled
- [ ] Secrets masked in logs and model_dump()
- [ ] Production placeholder detection active

## Football Domain

- [ ] Metrics always evaluated with context (game state, opponent quality, league strength)
- [ ] Reliability reflects overall data quality, not cherry-picked best case
- [ ] Agreement formula is asymmetric (false positive cost > false negative cost)
- [ ] Percentile calculation uses versioned anchors, not raw averages
- [ ] Minimum games underpinning gate enforced before scoring
- [ ] Data quality grade caps confidence appropriately

## Database

- [ ] All ORM tables have TimestampMixin
- [ ] All data tables (non-system) have ProvenanceMixin
- [ ] No nullable FKs that are never queried
- [ ] Single Base/metadata registry across all models
- [ ] N+1 query patterns eliminated (use JOIN or IN)
- [ ] Static data (anchors, definitions) cached, not re-fetched

## API

- [ ] Response schemas fully typed (no list[object])
- [ ] Pagination has max page_size enforced
- [ ] All validators check complete field combinations
- [ ] Error responses are consistent (code + detail format)
- [ ] CORS middleware present

## Testing

- [ ] Domain logic unit tests (no I/O)
- [ ] API endpoint integration tests (FastAPI TestClient)
- [ ] Repository tests against real PostgreSQL (integration marker)
- [ ] Seed data exercises edge cases (low reliability, missing metrics)
- [ ] Auth flow end-to-end tested

## CI/CD

- [ ] Constitution checker passes (R1-R6)
- [ ] ruff lint clean
- [ ] mypy --strict clean
- [ ] Dependency vulnerability scanning (pip-audit or equivalent)
- [ ] Lock file enforced (--frozen in CI)

---

## Finding Template

```markdown
### [SEVERITY] [Category] — path/to/file.py:line_number

**Problem:** What is wrong

**Impact:** What happens in production

**Fix:** Concrete code change
```

## Severity Levels

- **CRITICAL**: Security breach, data loss, production outage
- **HIGH**: Incorrect behavior, performance degradation, scalability blocker
- **MEDIUM**: Code quality, maintainability, potential future issues
- **LOW**: Style, minor improvements, technical debt
