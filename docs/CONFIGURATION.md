# Configuration Management (FAZ 009)

Single source of truth for runtime configuration: `backend/src/scout/common/config.py`
(one `Settings` class, pydantic-settings). Everything else imports `get_settings()`.

## Rules

1. **One prefix**: every variable is `SC_*`. No ad-hoc `os.environ` reads in application code.
2. **Precedence**: real environment variables > `<repo>/.env` file > field defaults.
   The `.env` path is anchored to the repo root, independent of the process CWD.
3. **Typed & validated**: wrong types, out-of-range values, and unknown
   environments fail at startup (fail fast), not at first request.
4. **Secrets are `SecretStr`**: `SC_JWT_SECRET` and `SC_OBJECT_STORE_SECRET_KEY`
   are masked in `model_dump()`/logs.
5. **Production guard**: with `SC_ENVIRONMENT=production`, placeholder secrets
   (`change-me-in-production…`, `scout-secret`, …) are rejected at startup.
   `SC_JWT_SECRET` additionally requires ≥32 bytes in every environment (HS256,
   RFC 7518 §3.2 — PyJWT emits `InsecureKeyLengthWarning` below that).
6. **Sync enforcement**: `.env.example` keys must map to Settings fields —
   constitution rule R7 + `tests/test_config.py::test_env_example_sync`.
   `SC_ENV` is not a thing; the canonical key is `SC_ENVIRONMENT`.

## Variables

| Env var | Type | Default | Secret | Description |
|---------|------|---------|--------|-------------|
| `SC_ENVIRONMENT` | dev/test/prod | development | – | Runtime environment; production enables secret guards |
| `SC_DEBUG` | bool | false | – | FastAPI debug mode |
| `SC_LOG_LEVEL` | str | INFO | – | structlog level |
| `SC_API_PREFIX` | str | /v1 | – | API route prefix |
| `SC_TENANT_HEADER` | str | X-Tenant-Id | – | Tenant identification header |
| `SC_CORS_ORIGINS` | list[str] | ["http://localhost:3000"] | – | JSON array of allowed origins (env value must be valid JSON) |
| `SC_DATABASE_URL` | str | postgresql+asyncpg://… | – | Single async SQLAlchemy URL (ADR-012: only machinery) |
| `SC_REDIS_URL` | str | redis://localhost:6379/0 | – | Redis connection URL |
| `SC_RAW_STORE_PATH` | str | ./data/raw_store.duckdb | – | Local DuckDB raw store (FAZ 023 moves this to MinIO) |
| `SC_OBJECT_STORE_ENDPOINT` | str | http://localhost:9000 | – | S3-compatible endpoint (MinIO) |
| `SC_OBJECT_STORE_ACCESS_KEY` | str | scout | – | Object store access key |
| `SC_OBJECT_STORE_SECRET_KEY` | SecretStr | scout-secret | **yes** | Object store secret key |
| `SC_OBJECT_STORE_BUCKET_RAW` | str | scout-raw | – | Raw data bucket |
| `SC_OBJECT_STORE_BUCKET_MLFLOW` | str | mlflow-artifacts | – | MLflow artifact bucket |
| `SC_JWT_SECRET` | SecretStr | change-me-in-production-0123456789abcdef | **yes** | HS256 signing secret — must be replaced in production, min 32 bytes (enforced everywhere) |
| `SC_JWT_TTL_MINUTES` | int | 60 | – | Access token lifetime |
| `SC_JWT_ISSUER` | str | scout-api | – | JWT `iss` claim (verified on decode) |
| `SC_JWT_AUDIENCE` | str | scout-api | – | JWT `aud` claim (verified on decode) |
| `SC_JWT_KEY_ID` | str | scout-1 | – | JWT `kid` header for key rotation |
| `SC_RATE_LIMIT_PER_MINUTE` | int | 120 | – | Per-IP API rate limit |
| `SC_MINIMUM_GAMES_UNDERPINNING` | int | 10 | – | MGU gate for decision confidence |
| `SC_CONFIDENCE_DATA_QUALITY_CAP` | float | 0.80 | – | Confidence cap from data quality |
| `SC_CONFIDENCE_AGREEMENT_WEIGHT` | float | 0.70 | – | Agreement weight in confidence |
| `SC_VERDICT_RECOMMEND_THRESHOLD` | float | 0.65 | – | Recommend verdict threshold |
| `SC_VERDICT_AVOID_THRESHOLD` | float | 0.40 | – | Avoid verdict threshold |
| `SC_LLM_EXPLAINER_ENABLED` | bool | false | – | LLM explainer feature flag |
| `SC_MODEL_VERSION` | str | calibrated-glm-v1 | – | Active model version |
| `SC_TRAINING_VERSION` | str | features-2026-01 | – | Training data version |
| `SC_MODEL_REGISTRY_URI` | str | http://localhost:5000 | – | MLflow tracking/registry URI |
| `SC_MAX_JOB_ATTEMPTS` | int | 3 | – | Job retry budget |
| `SC_BULK_EVENTS_CHUNK_SIZE` | int | 5000 | – | Bulk ingestion chunk size |
| `SC_INGEST_QUEUE` | str | ingestion | – | Redis job queue name |
| `SC_OTEL_ENABLED` | bool | false | – | OpenTelemetry instrumentation flag (FAZ 010) |
| `SC_OTEL_EXPORTER_OTLP_ENDPOINT` | str | http://localhost:4318 | – | OTLP/HTTP collector endpoint |
| `SC_OTEL_SERVICE_NAME` | str | scout-api | – | OTel service.name |
| `SC_OTEL_SAMPLE_RATIO` | float | 1.0 | – | Parent-based trace sampling ratio |

## Environments

| Environment | Config source | Secrets |
|-------------|---------------|---------|
| development | `.env` at repo root + defaults | local placeholders OK |
| test | env vars / defaults | no production guards; tests isolate `SC_` vars |
| production | environment variables only (managed secret store) | all placeholders rejected at startup |

## Notes

- `SC_DEBUG` is dev-only by convention; code must not branch on it for security decisions.
- Adding a setting: add the field to `Settings` **and** an `SC_*` line in
  `.env.example` (R7 fails otherwise). Run `uv run pytest tests/test_config.py`.
- Secrets never appear in `Settings.model_dump()` output (masked as `**********`).
