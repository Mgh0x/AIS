"""Local raw-artifact storage (FAZ 021).

Implements the ``RawArtifactStore`` port with a content-addressed directory
layout under a configured root: ``<root>/<sha256-prefix>/<sha256>/<object_key>``
is not used — FAZ 023 owns the final lake layout — so this implementation is
explicitly a *dev/port fidelity* store: one file per object_key under the
root, flat, with WORM-by-convention (nothing here overwrites, and ``save``
refuses to clobber an existing object). Path traversal is rejected the same
way ``RawManifest`` validates ``object_key``.
"""

from __future__ import annotations

from pathlib import Path

from scout.application.ingestion import RawArtifactStore


class LocalFileRawArtifactStore(RawArtifactStore):
    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, object_key: str) -> Path:
        if not object_key or object_key.startswith("/") or ".." in object_key:
            raise ValueError("object_key must be a relative, traversal-free path")
        return (self._root / object_key).resolve()

    async def save(self, object_key: str, content: bytes) -> None:
        path = self._resolve(object_key)
        if path.exists():
            raise FileExistsError(f"raw artifact '{object_key}' already exists")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    async def exists(self, object_key: str) -> bool:
        return self._resolve(object_key).exists()

    async def read(self, object_key: str) -> bytes | None:
        path = self._resolve(object_key)
        return path.read_bytes() if path.exists() else None

    def path_for(self, object_key: str) -> Path:
        return self._resolve(object_key)
