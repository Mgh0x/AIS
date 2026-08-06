"""Configuration management tests (FAZ 009).

Covers: default parsing, env-var override/precedence, CORS list parsing,
fail-fast validation, production secret guards, SecretStr masking, dotenv
loading from the anchored repo-root path, and the .env.example↔Settings
sync contract (constitution R7).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from scout.common import config as config_module
from scout.common.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

EXPECTED_ENV_KEYS = {f"SC_{name.upper()}" for name in Settings.model_fields}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in EXPECTED_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.environment == "development"
    assert settings.debug is False
    assert settings.api_prefix == "/v1"
    assert settings.cors_origins == ["http://localhost:3000"]
    assert settings.jwt_ttl_minutes == 60
    assert settings.object_store_secret_key.get_secret_value() == "scout-secret"
    assert settings.is_production() is False


def test_env_override_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_ENVIRONMENT", "test")
    monkeypatch.setenv("SC_DEBUG", "true")
    monkeypatch.setenv("SC_JWT_TTL_MINUTES", "15")
    monkeypatch.setenv("SC_CORS_ORIGINS", '["http://a.example", "http://b.example"]')
    settings = Settings(_env_file=None)
    assert settings.environment == "test"
    assert settings.debug is True
    assert settings.jwt_ttl_minutes == 15
    assert settings.cors_origins == ["http://a.example", "http://b.example"]


def test_cors_json_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_CORS_ORIGINS", '["http://one.example"]')
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://one.example"]


def test_invalid_environment_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_ENVIRONMENT", "staging")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_invalid_threshold_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_VERDICT_RECOMMEND_THRESHOLD", "1.5")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_invalid_nonpositive_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_RATE_LIMIT_PER_MINUTE", "0")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_production_rejects_placeholder_jwt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="SC_JWT_SECRET"):
        Settings(_env_file=None)


def test_short_jwt_secret_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_JWT_SECRET", "too-short")
    with pytest.raises(ValidationError, match="32 bytes"):
        Settings(_env_file=None)


def test_production_rejects_placeholder_object_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SC_ENVIRONMENT", "production")
    monkeypatch.setenv("SC_JWT_SECRET", "a-real-256-bit-secret-value-0123456789")
    with pytest.raises(ValidationError, match="SC_OBJECT_STORE_SECRET_KEY"):
        Settings(_env_file=None)


def test_production_accepts_real_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_ENVIRONMENT", "production")
    monkeypatch.setenv("SC_JWT_SECRET", "a-real-256-bit-secret-value-0123456789")
    monkeypatch.setenv("SC_OBJECT_STORE_SECRET_KEY", "a-real-object-store-key-012345")
    settings = Settings(_env_file=None)
    assert settings.is_production() is True
    assert settings.jwt_secret.get_secret_value() == "a-real-256-bit-secret-value-0123456789"


def test_secrets_masked_in_dump() -> None:
    settings = Settings(_env_file=None)
    dumped = settings.model_dump(mode="json")
    assert dumped["jwt_secret"] == "**********"
    assert "change-me-in-production" not in dumped["jwt_secret"]
    assert dumped["object_store_secret_key"] == "**********"
    assert "scout-secret" not in dumped["object_store_secret_key"]


def test_database_url_is_async_only() -> None:
    """ADR-012: single async machinery — no sync driver seam remains."""
    settings = Settings(_env_file=None)
    assert "+asyncpg" in settings.database_url
    assert not hasattr(settings, "sync_database_url")


def test_dotenv_file_loaded(tmp_path: Path) -> None:
    env_file = tmp_path / "test.env"
    env_file.write_text("SC_LOG_LEVEL=WARNING\nSC_DEBUG=true\n", encoding="utf-8")
    settings = Settings(_env_file=env_file)
    assert settings.log_level == "WARNING"
    assert settings.debug is True


def test_env_file_anchored_to_repo_root() -> None:
    assert config_module._ENV_FILE == REPO_ROOT / ".env"


def test_env_example_sync() -> None:
    """Every SC_ key in .env.example must map to a Settings field and back."""
    example_keys = {
        line.split("=", 1)[0]
        for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
        if line.startswith("SC_") and "=" in line
    }
    assert example_keys, "no SC_ keys found in .env.example"
    missing_fields = example_keys - EXPECTED_ENV_KEYS
    undocumented = EXPECTED_ENV_KEYS - example_keys
    assert missing_fields == set(), f"keys without Settings field: {missing_fields}"
    assert undocumented == set(), f"settings without .env.example key: {undocumented}"


def test_get_settings_cache_and_reload() -> None:
    config_module.reload_settings()
    first = config_module.get_settings()
    second = config_module.get_settings()
    assert first is second
    config_module.reload_settings()
    assert config_module.get_settings() is not first
