"""Password hashing (BC-1 identity; OWASP-recommended Argon2id).

OWASP Password Storage Cheat Sheet (2024+): for new deployments use Argon2id,
a memory-hard KDF, never a fast hash. Production parameters default to
m=64 MiB, t=3, p=1 (2026 guidance); tests inject tiny parameters to stay
fast. `verify` never raises on malformed/unknown hashes — it returns False
so a corrupted record can not be distinguished from a wrong password here.
"""

from __future__ import annotations

from typing import Protocol

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# OWASP 2026 baseline for Argon2id (m in KiB, t = iterations, p = parallelism).
_DEFAULT_MEMORY_KB = 65536
_DEFAULT_TIME_COST = 3
_DEFAULT_PARALLELISM = 4


class PasswordHasherProtocol(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, encoded_hash: str) -> bool: ...


class Argon2PasswordHasher:
    """Argon2id hasher producing PHC-format strings (``$argon2id$...``)."""

    def __init__(
        self,
        *,
        memory_cost_kib: int = _DEFAULT_MEMORY_KB,
        time_cost: int = _DEFAULT_TIME_COST,
        parallelism: int = _DEFAULT_PARALLELISM,
    ) -> None:
        self._ph = PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost_kib,
            parallelism=parallelism,
        )

    def hash(self, password: str) -> str:
        return self._ph.hash(password)

    def verify(self, password: str, encoded_hash: str) -> bool:
        try:
            return self._ph.verify(encoded_hash, password)
        except (VerificationError, InvalidHashError):
            return False


def build_argon2_hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher()
