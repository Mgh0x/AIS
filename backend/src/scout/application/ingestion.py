"""Raw Data Ingestion use cases (FAZ 021).

``IngestionService`` is the single boundary through which a provider adapter
(``ProviderAdapterPort``, contract frozen in ``application/ingestion_ports.py``)
lands raw bytes. It is deliberately the *only* sanctioned path: the adapter
fetches and verifies, the service orchestrates, and the existing FAZ 019 gate
(``ProvenanceService.assert_ingest_allowed``) plus WORM manifest registry
(``register_raw_manifest``) remain the authorities for licensing and
immutability — nothing here can be bypassed by a mis-behaved adapter, because
the service itself never writes a manifest without going through the gate and
``register_raw_manifest`` re-checks the gate internally.

The service also recomputes the payload's SHA-256 itself and compares it to
the digest the adapter returned, so a corrupt or lying adapter surfaces as a
recorded :attr:`IngestionState.CHECKSUM_FAILED` instead of a bad manifest.

Failure semantics: expected failures (license denied, fetch/validation/
checksum/storage failure) are **recorded as terminal run states**, never
raised — a failed validation can never be mistaken for a ready artifact and
an ingest that was never stored is auditably distinct from one that was.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from hashlib import sha256
from typing import Protocol

from scout.application.ingestion_ports import ProviderAdapterPort, RawPayload
from scout.application.provenance import ProvenanceRepository, ProvenanceService
from scout.common.errors import ConflictError
from scout.domain.ingestion import (
    CapabilityDeclaration,
    DataCapability,
    IngestionRun,
    IngestionState,
)
from scout.domain.provenance import DataUsePurpose
from scout.shared import CompetitionId, DatasetId, IngestBlockedError, SeasonId, SourceVersion

#: Artifact-size guardrail. 99 MiB is the documented boundary for the largest
#: raw objects (match/event files stay far below); anything larger is
#: rejected before it reaches the store. Approaching 90% warns on the run.
_MAX_RAW_ARTIFACT_BYTES = 99 * 1024 * 1024
_WARN_THRESHOLD_RATIO = 0.90
_SHA256_RE = re.compile(r"[0-9a-f]{64}")


class RawArtifactStore(Protocol):
    """Storage for raw artifact *bytes*; the DB owns only manifest metadata.

    The FAZ 023 raw-lake layout may replace the local implementation with
    object storage; the service depends only on this port.
    """

    async def save(self, object_key: str, content: bytes) -> None: ...

    async def exists(self, object_key: str) -> bool: ...

    async def read(self, object_key: str) -> bytes | None: ...


class IngestionRepository(Protocol):
    """Persistence for ingestion runs and capability declarations."""

    async def save_run(self, run: IngestionRun) -> None: ...

    async def get_run_by_key(
        self, dataset_id: DatasetId, object_key: str
    ) -> IngestionRun | None: ...

    async def save_capability(self, declaration: CapabilityDeclaration) -> None: ...

    async def get_capability(
        self,
        *,
        dataset_id: DatasetId,
        capability: DataCapability,
        competition_id: CompetitionId | None,
        season_id: SeasonId | None,
    ) -> CapabilityDeclaration | None: ...

    async def list_capabilities(self, dataset_id: DatasetId) -> list[CapabilityDeclaration]: ...


class IngestionService:
    def __init__(
        self,
        *,
        provenance: ProvenanceService,
        provenance_repo: ProvenanceRepository,
        runs: IngestionRepository,
    ) -> None:
        self._provenance = provenance
        self._provenance_repo = provenance_repo
        self._runs = runs

    # -------------------------------------------------------------- ingest

    async def ingest_resource(
        self,
        *,
        dataset_id: DatasetId,
        adapter: ProviderAdapterPort,
        store: RawArtifactStore,
        resource_ref: str,
        object_key: str,
        media_type: str,
        provider_version: str,
        max_artifact_bytes: int = _MAX_RAW_ARTIFACT_BYTES,
        source: SourceVersion | None = None,
    ) -> IngestionRun:
        """Run one raw artifact through the full ingestion boundary.

        Never raises for expected failures — it returns the run in its
        terminal state. Only genuinely unexpected errors propagate.
        """
        run = IngestionRun(
            id=str(uuid.uuid4()),
            dataset_id=dataset_id,
            object_key=object_key,
            resource_ref=resource_ref,
            media_type=media_type,
            provider_version=provider_version,
            acquired_at=datetime.now(UTC),
            source=source,
        )
        purpose = adapter.declared_purpose()

        run = await self._guard_license(run, dataset_id, purpose)
        if run.state.is_failure:
            return run

        run, payload = await self._fetch(run, adapter, resource_ref)
        if run.state.is_failure:
            return run

        if payload is None:
            raise RuntimeError("internal error: fetch succeeded without a payload")
        run = await self._validate(run, payload, adapter, max_artifact_bytes)
        if run.state.is_failure:
            return run

        if payload is None:
            raise RuntimeError("internal error: fetch succeeded without a payload")
        return await self._land(run, dataset_id, purpose, payload, store)

    # ------------------------------------------------------- capabilities

    async def declare_capability(self, declaration: CapabilityDeclaration) -> CapabilityDeclaration:
        """Record/replace one capability fact (zero and unknown stay distinct)."""
        await self._runs.save_capability(declaration)
        return declaration

    async def list_capabilities(self, dataset_id: DatasetId) -> list[CapabilityDeclaration]:
        return await self._runs.list_capabilities(dataset_id)

    async def get_capability(
        self,
        *,
        dataset_id: DatasetId,
        capability: DataCapability,
        competition_id: CompetitionId | None = None,
        season_id: SeasonId | None = None,
    ) -> CapabilityDeclaration | None:
        return await self._runs.get_capability(
            dataset_id=dataset_id,
            capability=capability,
            competition_id=competition_id,
            season_id=season_id,
        )

    # --------------------------------------------------------------- steps

    async def _guard_license(
        self, run: IngestionRun, dataset_id: DatasetId, purpose: DataUsePurpose
    ) -> IngestionRun:
        """The executable RISK-002 gate — a denial lands as a recorded state."""
        try:
            await self._provenance.assert_ingest_allowed(dataset_id, purpose=purpose)
        except IngestBlockedError as exc:
            run = run.transition(
                IngestionState.LICENSE_DENIED, error_message="; ".join(exc.reasons)
            )
        await self._runs.save_run(run)
        return run

    async def _fetch(
        self,
        run: IngestionRun,
        adapter: ProviderAdapterPort,
        resource_ref: str,
    ) -> tuple[IngestionRun, RawPayload | None]:
        run = run.transition(IngestionState.FETCHED)
        try:
            payload = await adapter.fetch(resource_ref=resource_ref)
        except Exception as exc:
            run = run.transition(IngestionState.FETCH_FAILED, error_message=str(exc))
            await self._runs.save_run(run)
            return run, None
        await self._runs.save_run(run)
        return run, payload

    async def _validate(
        self,
        run: IngestionRun,
        payload: RawPayload,
        adapter: ProviderAdapterPort,
        max_artifact_bytes: int,
    ) -> IngestionRun:
        if len(payload.content) > max_artifact_bytes:
            run = run.transition(IngestionState.VALIDATED)
            return run.transition(
                IngestionState.VALIDATION_FAILED,
                error_message=(
                    f"artifact {len(payload.content)} bytes exceeds the configured maximum "
                    f"{max_artifact_bytes} bytes"
                ),
            )
        try:
            adapter_digest = await adapter.verify(payload)
        except Exception as exc:
            run = run.transition(IngestionState.VALIDATED)
            return run.transition(IngestionState.CHECKSUM_FAILED, error_message=str(exc))
        actual = sha256(payload.content).hexdigest()
        run = run.transition(IngestionState.VALIDATED)
        if adapter_digest != actual:
            return run.transition(
                IngestionState.CHECKSUM_FAILED,
                error_message=(
                    f"adapter digest {adapter_digest[:16]}… does not match computed digest "
                    f"{actual[:16]}… for {payload.object_key}"
                ),
            )
        if _SHA256_RE.fullmatch(actual) is None:
            return run.transition(
                IngestionState.CHECKSUM_FAILED, error_message="digest is not a SHA-256 hex"
            )
        near_limit = len(payload.content) >= int(max_artifact_bytes * _WARN_THRESHOLD_RATIO)
        return _with_payload_meta(
            run,
            payload,
            warning="artifact approaches the configured size limit" if near_limit else None,
        )

    async def _land(
        self,
        run: IngestionRun,
        dataset_id: DatasetId,
        purpose: DataUsePurpose,
        payload: RawPayload,
        store: RawArtifactStore,
    ) -> IngestionRun:
        existing = await self._provenance_repo.get_raw_manifest_by_key(payload.object_key)
        if existing is not None:
            if existing.content_sha256 == self._digest(run):
                run = run.transition(IngestionState.STORED)
                run = _with_note(run, "duplicate content — no new manifest written")
                await self._runs.save_run(run)
                return run
            run = run.transition(
                IngestionState.CHECKSUM_FAILED,
                error_message=(
                    f"object_key '{payload.object_key}' already holds different content — "
                    "register under a new versioned object_key/provider_version (ADR-021 rule 2: "
                    "provider version is identity, never an overwrite)"
                ),
            )
            await self._runs.save_run(run)
            return run

        try:
            await store.save(payload.object_key, payload.content)
        except Exception as exc:
            run = run.transition(IngestionState.STORAGE_FAILED, error_message=str(exc))
            await self._runs.save_run(run)
            return run
        run = run.transition(IngestionState.STORED)
        await self._runs.save_run(run)

        try:
            await self._provenance.register_raw_manifest(
                dataset_id=dataset_id,
                object_key=payload.object_key,
                content_sha256=self._digest(run),
                byte_size=run.byte_size or 0,
                media_type=payload.media_type,
                acquired_at=payload.acquired_at,
                provider_version=payload.provider_version,
                purpose=purpose,
            )
        except IngestBlockedError as exc:
            run = run.transition(
                IngestionState.LICENSE_DENIED, error_message="; ".join(exc.reasons)
            )
            await self._runs.save_run(run)
            return run
        except ConflictError:
            existing = await self._provenance_repo.get_raw_manifest_by_key(payload.object_key)
            if existing is not None and existing.content_sha256 == self._digest(run):
                run = _with_note(run, "duplicate content — no new manifest written")
            else:
                run = run.transition(
                    IngestionState.CHECKSUM_FAILED,
                    error_message="object_key raced another registration with different content",
                )
            await self._runs.save_run(run)
            return run

        run = run.transition(IngestionState.READY_FOR_NORMALIZATION)
        await self._runs.save_run(run)
        return run

    # --------------------------------------------------------------- helpers

    @staticmethod
    def _digest(run: IngestionRun) -> str:
        if run.content_sha256 is None:
            raise ValueError("run has no computed digest")
        return run.content_sha256


def _with_payload_meta(
    run: IngestionRun, payload: RawPayload, *, warning: str | None
) -> IngestionRun:
    """Return ``run`` carrying the validated payload's verified metadata."""
    return IngestionRun(
        id=run.id,
        dataset_id=run.dataset_id,
        object_key=run.object_key,
        state=run.state,
        purpose=run.purpose,
        content_sha256=sha256(payload.content).hexdigest(),
        byte_size=len(payload.content),
        media_type=payload.media_type,
        provider_version=payload.provider_version,
        resource_ref=run.resource_ref,
        error_message=run.error_message,
        warning=warning,
        note=run.note,
        acquired_at=payload.acquired_at,
        source=run.source,
        created_at=run.created_at,
        updated_at=datetime.now(UTC),
    )


def _with_note(run: IngestionRun, note: str) -> IngestionRun:
    return IngestionRun(
        id=run.id,
        dataset_id=run.dataset_id,
        object_key=run.object_key,
        state=run.state,
        purpose=run.purpose,
        content_sha256=run.content_sha256,
        byte_size=run.byte_size,
        media_type=run.media_type,
        provider_version=run.provider_version,
        resource_ref=run.resource_ref,
        error_message=run.error_message,
        warning=run.warning,
        note=note,
        acquired_at=run.acquired_at,
        source=run.source,
        created_at=run.created_at,
        updated_at=datetime.now(UTC),
    )
