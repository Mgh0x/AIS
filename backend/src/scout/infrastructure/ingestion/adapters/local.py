"""Local read-only mirror adapter (FAZ 021).

Concrete ``ProviderAdapterPort`` implementation that opens the FAZ 021
ingestion contract end-to-end: it fetches real bytes from a *read-only local
mirror* of an open-data distribution (no network, no SSRF surface), computes
a real SHA-256 of the bytes, and declares the ``INGEST`` purpose — so every
ingest flows through the same ``ProvenanceService`` gate + WORM manifest
registry that the Stats adapter (FAZ 022) and any later provider must pass.

Deliberately provider-neutral and non-normalizing: bytes are handed over
unmodified, per the ingested-raw contract in ``application/ingestion_ports.py``.
The adapter is additive (no schema change to existing tables) and safe to
disable without data loss — the FAZ 021 rollback criterion.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from scout.application.ingestion_ports import ProviderAdapterPort, RawPayload
from scout.domain.provenance import DataUsePurpose


class LocalArtifactAdapter(ProviderAdapterPort):
    """Reads one relative artifact path out of a read-only mirror directory."""

    def __init__(self, root: Path, *, provider_version: str) -> None:
        self._root = _resolve_root(root)
        self._provider_version = provider_version

    def _resolve(self, resource_ref: str) -> Path:
        if not resource_ref or resource_ref.startswith("/") or ".." in resource_ref:
            raise ValueError("resource_ref must be a relative, traversal-free path")
        raw = (self._root / resource_ref).resolve()
        if self._root not in raw.parents:
            raise ValueError(f"resource_ref '{resource_ref}' escapes the mirror root")
        return raw

    async def fetch(self, *, resource_ref: str) -> RawPayload:
        path = self._resolve(resource_ref)
        if not path.is_file():
            raise FileNotFoundError(f"mirror artifact '{resource_ref}' does not exist")
        content = path.read_bytes()
        return RawPayload(
            object_key=resource_ref,
            content=content,
            media_type=_media_type_for(resource_ref),
            provider_version=self._provider_version,
            acquired_at=datetime.now(UTC),
        )

    async def verify(self, payload: RawPayload) -> str:
        return hashlib.sha256(payload.content).hexdigest()

    def declared_purpose(self) -> DataUsePurpose:
        return DataUsePurpose.INGEST


def _resolve_root(root: Path) -> Path:
    root = Path(root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"mirror root '{root}' is not a directory")
    return root


def _media_type_for(resource_ref: str) -> str:
    suffix = Path(resource_ref).suffix.lower()
    if suffix in (".json", ".jsonl"):
        return "application/json"
    if suffix == ".csv":
        return "text/csv"
    if suffix == ".xml":
        return "application/xml"
    return "application/octet-stream"
