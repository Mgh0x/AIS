"""Canonical backend configuration (merged FAZ 002, hardened FAZ 009).

One env prefix (`SC_`), one Settings class, strict Pydantic validation.
Everything configurable; no magic numbers in domain code.

Config management rules (FAZ 009):
- The dotenv file is anchored to the repo root (``<repo>/.env``), so the
  resolved path never depends on the process CWD.
- Precedence: environment variables > ``.env`` file > field defaults.
- Secrets are typed ``SecretStr`` so ``model_dump()``/logging mask them.
- In production, placeholder secrets are rejected at startup (fail fast).
- ``.env.example`` must stay in sync with these fields — enforced by
  constitution rule R7 and ``tests/test_config.py``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]

_ENV_FILE = Path(__file__).resolve().parents[4] / ".env"

_PLACEHOLDER_SECRETS = {
    "change-me-in-production",
    "change-me-in-production-0123456789abcdef",
    "scout-secret",
    "secret",
    "changeme",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SC_",
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    environment: Environment = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/v1"
    tenant_header: str = "X-Tenant-Id"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- Database (single async machinery, ADR-012) ---
    database_url: str = "postgresql+asyncpg://scout:scout@localhost:5432/scout"
    # Least-privilege split (FAZ 020 remediation, RISK-018): the app should run
    # as a non-owner role that cannot ALTER/DISABLE TRIGGER on WORM tables.
    # Alembic needs the owning role to create/alter schema objects. When unset,
    # migrations fall back to `database_url` (pre-split / bootstrap behavior).
    migration_database_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"

    # --- Raw store (object storage; raw-data lake layout FAZ 023) ---
    raw_store_path: str = "./data/raw_store.duckdb"
    object_store_endpoint: str = "http://localhost:9000"
    object_store_access_key: str = "scout"
    object_store_secret_key: SecretStr = SecretStr("scout-secret")
    object_store_bucket_raw: str = "scout-raw"
    object_store_bucket_mlflow: str = "mlflow-artifacts"

    # --- Security ---
    jwt_secret: SecretStr = SecretStr("change-me-in-production-0123456789abcdef")
    jwt_ttl_minutes: int = 60
    jwt_issuer: str = "scout-api"
    jwt_audience: str = "scout-api"
    jwt_key_id: str = "scout-1"
    rate_limit_per_minute: int = 120

    # --- Decision engine ---
    minimum_games_underpinning: int = 10
    confidence_data_quality_cap: float = 0.80
    confidence_agreement_weight: float = 0.70
    verdict_recommend_threshold: float = 0.65
    verdict_avoid_threshold: float = 0.40

    # --- ML / LLM ---
    llm_explainer_enabled: bool = False
    model_version: str = "calibrated-glm-v1"
    training_version: str = "features-2026-01"
    model_registry_uri: str = "http://localhost:5000"

    # --- Jobs (FAZ 029/091) ---
    max_job_attempts: int = 3
    bulk_events_chunk_size: int = 5000
    ingest_queue: str = "ingestion"

    # --- Observability ---
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str = "http://localhost:4318"
    otel_service_name: str = "scout-api"
    otel_sample_ratio: float = 1.0

    @field_validator("environment")
    @classmethod
    def _validate_environment(cls, value: str) -> str:
        if value not in ("development", "test", "production"):
            raise ValueError("environment must be development|test|production")
        return value

    @field_validator("verdict_recommend_threshold", "verdict_avoid_threshold")
    @classmethod
    def _thresholds_in_range(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("verdict threshold out of [0,1]")
        return value

    @field_validator("minimum_games_underpinning", "rate_limit_per_minute")
    @classmethod
    def _positive_int(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be > 0")
        return value

    @field_validator("otel_sample_ratio")
    @classmethod
    def _sample_ratio_in_range(cls, value: float) -> float:
        if not 0.0 < value <= 1.0:
            raise ValueError("otel_sample_ratio out of (0,1]")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_min_length(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("SC_JWT_SECRET must be at least 32 bytes (HS256)")
        return value

    @model_validator(mode="after")
    def _guard_production_secrets(self) -> Settings:
        if self.environment != "production":
            return self
        if self.jwt_secret.get_secret_value() in _PLACEHOLDER_SECRETS:
            raise ValueError("SC_JWT_SECRET must not be a placeholder in production")
        if self.object_store_secret_key.get_secret_value() in _PLACEHOLDER_SECRETS:
            raise ValueError("SC_OBJECT_STORE_SECRET_KEY must not be a placeholder in production")
        return self

    # ------------------------------------------------------------ helpers

    def is_production(self) -> bool:
        return self.environment == "production"

    def resolved_migration_database_url(self) -> str:
        """URL Alembic should connect with: the owning role, not the app role."""
        return self.migration_database_url or self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> None:
    get_settings.cache_clear()
