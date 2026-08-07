"""Provider-neutral ingestion adapter contract (Phase 20.1, ADR-021).

This is a foundation *contract*, not an implementation. It defines what any
future provider adapter (StatsBomb at FAZ 022, others later) must satisfy to
write through the existing raw-manifest/licensing gate
(``ProvenanceService.register_raw_manifest`` /
``ProvenanceService.assert_ingest_allowed``, both already implemented and
tested). No concrete adapter exists yet — implementing one is FAZ 022+ work.

The gate this protocol must flow through already exists and is enforced:
purpose-aware licensing (``DataUsePurpose``), content-addressed immutability
(``content_sha256``, DB-level WORM as of migration 0009), and provenance
recording. A provider adapter that does not go through
``ProviderAdapterPort.fetch`` → ``verify`` → the provenance gate is not a
conforming adapter under this contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from scout.domain.provenance import DataUsePurpose


@dataclass(frozen=True, slots=True)
class RawPayload:
    """One immutable byte payload fetched from a provider, pre-registration.

    Produced by ``ProviderAdapterPort.fetch``; consumed by
    ``ProviderAdapterPort.verify`` and then
    ``ProvenanceService.register_raw_manifest``. Never mutated after
    creation — a changed payload is a new ``RawPayload``, never an edit.
    """

    object_key: str
    content: bytes
    media_type: str
    provider_version: str
    acquired_at: datetime


class ProviderAdapterPort(Protocol):
    """What every provider adapter (StatsBomb, others) must implement.

    Deliberately minimal: fetching and verifying bytes is provider-specific
    and belongs in each adapter; authorization, checksum enforcement, and
    immutable recording are NOT the adapter's responsibility — they already
    live in ``ProvenanceService`` and must never be bypassed or duplicated.
    """

    async def fetch(self, *, resource_ref: str) -> RawPayload:
        """Retrieve one raw resource from the provider, unmodified.

        Must not perform any transformation, normalization, or filtering —
        canonicalization happens downstream (FAZ 024, canonical event
        schema), never during fetch. The adapter's job is retrieval only.
        """
        ...

    async def verify(self, payload: RawPayload) -> str:
        """Compute and return the payload's SHA-256 content hash.

        The adapter computes this; ``ProvenanceService.register_raw_manifest``
        is the sole authority that persists it and enforces immutability —
        an adapter must never write directly to ``raw_manifests``.
        """
        ...

    def declared_purpose(self) -> DataUsePurpose:
        """The purpose this adapter's writes should be gated for.

        Every adapter call must go through
        ``ProvenanceService.assert_ingest_allowed(dataset_id, purpose=...)``
        before ``register_raw_manifest`` — this method exists so that gate
        call is never optional or adapter-specific.
        """
        ...
