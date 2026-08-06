# 03 — API

## 1. Style

- REST v1 under `/v1`, OpenAPI auto-generated, versioned in URL.
- JSON everywhere (`application/json`), UTC timestamps.
- Pagination `?page=&page_size=` (cursor pagination later for metric
  streams). Filtering and sorting are explicit, whitelisted keys.
- Validation at boundary (Pydantic), meaningful structured errors:
  `{"code": "ROLE_NOT_FOUND", "detail": "...", "request_id": "uuid"}`.
- Auth: `Authorization: Bearer <JWT>`; RBAC via `user_roles` plus active
  `tenant_memberships`. Global provenance routes require `platform_admin`.
- Rate limiting is currently process-local and config-driven; Redis-backed
  distributed throttling is required before multi-worker production.
- Decision creation accepts `Idempotency-Key`; the key is unique within a
  tenant and a retry returns the original decision without a second mutation.

## 2. Endpoints

### Decisions (core)
```
POST   /v1/decisions              → create decision record
  body  {club_id, player_id, role_id,
         transfer_fee_minor?, wage_weekly_minor?, budget_limit_minor?,
         constraint_version?, options: {explain_llm?, model_version?, metric_version?}}
  → 201 DecisionResponse (full audit contract, registry id/context included,
  async LLM off by default)

GET    /v1/decisions/{id}         → full decision record (+ every evidence)
GET    /v1/decisions?club_id=&player_id=&role_id=&model_version=&
                     verdict=&sort=&page=&page_size=  → paged, filtered
```

### Authentication
```
POST   /v1/auth/login              → create a server-side session and JWT
POST   /v1/auth/logout             → revoke the current session JTI
```

### Players
```
GET    /v1/players/{id}
GET    /v1/players?q=&competition_id=&position=&status=&sort=&page=
GET    /v1/players/{id}/metrics?season=&role_id=&game_state=
       → contextual metric bundle (each datum has full envelope)
```

### Clubs / roles / context
```
GET    /v1/clubs/{id}
GET    /v1/roles
GET    /v1/roles/{id}
GET    /v1/competitions
GET    /v1/league-strengths?competition_id=&season=
```

### Registry / ops
```
GET    /v1/models                       → model_registry listing
GET    /v1/models/{name}/versions/{v}   → params/metrics snapshot
GET    /v1/health/live  GET /v1/health/ready
```

## 3. Decision response contract (non-negotiable)

```json
{
  "id": "uuid",
  "verdict": "RECOMMENDED",
  "score": 0.82,
  "probability": 0.78,
  "confidence": 0.73,
  "ci_low": 0.62,
  "ci_high": 0.87,
  "rules_component": 0.74,
  "model_component": 0.80,
  "model_version": "calibrated-glm-v7",
  "training_version": "features-2026-01",
  "data_quality_grade": "B",
  "club": {"id": "...", "name": "..."},
  "player": {"id": "...", "name": "..."},
  "role": {"id": "...", "name": "..."},
  "evidence": [
    {
      "metric_key": "progressive_carries_p90",
      "value": 4.1, "percentile": 92, "norm_value": 0.88,
      "feature_importance": 0.21,
      "explanation": "Top decile across league levels."
    }
  ],
  "rationale": "optional LLM prose, grounded strictly in evidence above",
  "generated_at": "2026-08-04T09:00:00Z"
}
```

The response **is** the audit record: any consumer (or UEFA) can ask
*"why?"* and get the grounded, versioned answer with zero narrative drift.

## 4. Error taxonomy
`VALIDATION_ERROR`, `NOT_FOUND`, `FORBIDDEN`, `UNAUTHORIZED`,
`RATE_LIMITED`, `INSUFFICIENT_DATA` (decision attempted but no reliable
baseline), `CONFLICT`, `UPSTREAM_DEGRADED` (metrics unavailable),
`UNKNOWN`.
