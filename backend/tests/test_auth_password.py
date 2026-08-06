"""Argon2id password hashing (FAZ 013, OWASP 2026)."""

from __future__ import annotations

import pytest

pytest.importorskip("argon2")

from scout.features.auth.password import Argon2PasswordHasher, build_argon2_hasher

_FAST = {"memory_cost_kib": 32, "time_cost": 1, "parallelism": 1}


@pytest.fixture
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(**_FAST)


def test_hash_verify_roundtrip(hasher: Argon2PasswordHasher) -> None:
    encoded = hasher.hash("correct horse battery")
    assert encoded.startswith("$argon2id$")
    assert hasher.verify("correct horse battery", encoded) is True


def test_wrong_password_rejected(hasher: Argon2PasswordHasher) -> None:
    encoded = hasher.hash("correct-password")
    assert hasher.verify("wrong-password", encoded) is False


def test_unique_salt_each_hash(hasher: Argon2PasswordHasher) -> None:
    assert hasher.hash("same-password") != hasher.hash("same-password")


def test_verify_invalid_hash_returns_false_not_raises(hasher: Argon2PasswordHasher) -> None:
    assert hasher.verify("any", "not-a-hash") is False
    assert hasher.verify("any", "") is False


def test_production_hasher_uses_owasp_grade_parameters() -> None:
    ph = build_argon2_hasher()
    encoded = ph.hash("owasp-check")
    # PHC: $argon2id$v=19$m=65536,t=3,p=4$...
    params = encoded.split("$")[3]
    assert params == "m=65536,t=3,p=4"
