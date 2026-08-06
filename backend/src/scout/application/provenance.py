"""Data Provenance & Licensing use cases (FAZ 019).

``ProvenanceService`` is the single entry point that keeps the ledger honest:

- register/idempotent writes are unique-name/code guarded,
- ``compliance(dataset_id)`` recomputes the ComplianceProfile from the *live*
  ledger rows (nothing cached at registration),
- ``assert_ingest_allowed(dataset_id)`` is the executable RISK-002 gate: it
  returns the profile when the dataset may land and raises
  ``shared.IngestBlockedError`` with the exact reasons otherwise. Every future
  provider adapter (FAZ 022+) must pass through this gate before a byte lands.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from scout.application.ports import Paged
from scout.common.errors import ConflictError, NotFoundError
from scout.domain.provenance import (
    ArtifactType,
    ComplianceProfile,
    Dataset,
    DatasetStatus,
    DataUsePurpose,
    License,
    LicenseFamily,
    LineageLink,
    Provider,
    ProviderKind,
    RawManifest,
    VerificationStatus,
    build_compliance_profile,
)
from scout.shared import (
    DatasetId,
    IngestBlockedError,
    LicenseId,
    LineageId,
    ProviderId,
)


class ProvenanceRepository(Protocol):
    """Persistence contract for the ledger — SQLAlchemy impl in infrastructure."""

    async def save_license(self, license_obj: License) -> None: ...
    async def save_provider(self, provider: Provider) -> None: ...
    async def save_dataset(self, dataset: Dataset) -> None: ...
    async def save_lineage(self, link: LineageLink) -> None: ...

    async def save_raw_manifest(self, manifest: RawManifest) -> None: ...

    async def get_raw_manifest_by_key(self, object_key: str) -> RawManifest | None: ...

    async def get_license_by_id(self, license_id: LicenseId) -> License | None: ...
    async def get_license_by_code(self, code: str) -> License | None: ...
    async def list_licenses(self, *, limit: int, offset: int) -> Paged[License]: ...

    async def get_provider_by_id(self, provider_id: ProviderId) -> Provider | None: ...
    async def get_provider_by_name(self, name: str) -> Provider | None: ...
    async def list_providers(
        self,
        *,
        verification: VerificationStatus | None,
        limit: int,
        offset: int,
    ) -> Paged[Provider]: ...

    async def get_dataset_by_id(self, dataset_id: DatasetId) -> Dataset | None: ...
    async def get_dataset_by_name(self, name: str) -> Dataset | None: ...
    async def list_datasets(
        self,
        *,
        status: DatasetStatus | None,
        limit: int,
        offset: int,
    ) -> Paged[Dataset]: ...

    async def get_lineage_by_ref(
        self, artifact_type: ArtifactType, artifact_ref: str
    ) -> LineageLink | None: ...
    async def list_lineage(
        self,
        *,
        dataset_id: DatasetId | None,
        limit: int,
        offset: int,
    ) -> Paged[LineageLink]: ...


def require_nonblank(value: str, label: str) -> None:
    if not value or not value.strip():
        raise ValueError(f"{label} must not be empty")


class ProvenanceService:
    def __init__(self, repo: ProvenanceRepository) -> None:
        self._repo = repo

    # ------------------------------------------------------------- licenses

    async def register_license(
        self,
        *,
        code: str,
        name: str,
        family: LicenseFamily,
        attribution_required: bool | None,
        commercial_allowed: bool | None,
        redistribution_allowed: bool | None,
        share_alike: bool | None,
        ai_training_allowed: bool | None,
        open_definition_conformant: bool | None,
        url: str,
        notes: str = "",
    ) -> License:
        code = code.strip()
        require_nonblank(code, "license code")
        require_nonblank(name, "license name")
        require_nonblank(url, "license url")
        if await self._repo.get_license_by_code(code) is not None:
            raise ConflictError(f"license code '{code}' is already registered")
        license_obj = License(
            id=LicenseId(),
            code=code,
            name=name.strip(),
            family=family,
            attribution_required=attribution_required,
            commercial_allowed=commercial_allowed,
            redistribution_allowed=redistribution_allowed,
            share_alike=share_alike,
            ai_training_allowed=ai_training_allowed,
            open_definition_conformant=open_definition_conformant,
            url=url.strip(),
            notes=notes,
            created_at=datetime.now(UTC),
        )
        await self._repo.save_license(license_obj)
        return license_obj

    async def list_licenses(self, *, limit: int = 100, offset: int = 0) -> Paged[License]:
        return await self._repo.list_licenses(limit=limit, offset=offset)

    # ------------------------------------------------------------- providers

    async def register_provider(
        self,
        *,
        name: str,
        kind: ProviderKind,
        canonical_url: str,
        verification: VerificationStatus = VerificationStatus.UNVERIFIED,
        contact_email: str | None = None,
        notes: str = "",
    ) -> Provider:
        name = name.strip()
        require_nonblank(name, "provider name")
        require_nonblank(canonical_url, "canonical url")
        if await self._repo.get_provider_by_name(name) is not None:
            raise ConflictError(f"provider '{name}' is already registered")
        provider = Provider(
            id=ProviderId(),
            name=name,
            kind=kind,
            canonical_url=canonical_url.strip(),
            verification=verification,
            contact_email=contact_email,
            notes=notes,
            created_at=datetime.now(UTC),
        )
        await self._repo.save_provider(provider)
        return provider

    async def verify_provider(self, provider_id: ProviderId, *, verification_ref: str) -> Provider:
        require_nonblank(verification_ref, "verification ref")
        provider = await self._get_provider(provider_id)
        if provider.verification is VerificationStatus.BLOCKED:
            raise ConflictError(f"provider '{provider.name}' is blocked and cannot be verified")
        verified = Provider(
            id=provider.id,
            name=provider.name,
            kind=provider.kind,
            canonical_url=provider.canonical_url,
            verification=VerificationStatus.VERIFIED,
            contact_email=provider.contact_email,
            verified_at=datetime.now(UTC),
            verification_ref=verification_ref.strip(),
            notes=provider.notes,
            source=provider.source,
            created_at=provider.created_at,
        )
        await self._repo.save_provider(verified)
        return verified

    async def list_providers(
        self,
        *,
        verification: VerificationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Paged[Provider]:
        return await self._repo.list_providers(
            verification=verification, limit=limit, offset=offset
        )

    # -------------------------------------------------------------- datasets

    async def register_dataset(
        self,
        *,
        provider_id: ProviderId,
        license_id: LicenseId,
        name: str,
        coverage: str,
        attribution: str,
        permitted_uses: dict[str, object] | None = None,
        export_restrictions: dict[str, object] | None = None,
        notes: str = "",
    ) -> Dataset:
        name = name.strip()
        require_nonblank(name, "dataset name")
        require_nonblank(coverage, "dataset coverage")
        require_nonblank(attribution, "attribution")
        if await self._repo.get_dataset_by_name(name) is not None:
            raise ConflictError(f"dataset '{name}' is already registered")
        provider = await self._repo.get_provider_by_id(provider_id)
        if provider is None:
            raise NotFoundError(f"provider '{provider_id.value}' not found")
        license_obj = await self._repo.get_license_by_id(license_id)
        if license_obj is None:
            raise NotFoundError(f"license '{license_id.value}' not found")
        dataset = Dataset(
            id=DatasetId(),
            provider_id=provider_id,
            license_id=license_id,
            name=name,
            coverage=coverage.strip(),
            attribution=attribution.strip(),
            permitted_uses=permitted_uses or {},
            export_restrictions=export_restrictions or {},
            status=DatasetStatus.DRAFT,
            verified_at=None,
            verification_ref="",
            notes=notes,
            created_at=datetime.now(UTC),
        )
        await self._repo.save_dataset(dataset)
        return dataset

    async def verify_dataset(
        self, dataset_id: DatasetId, *, verification_ref: str, notes: str = ""
    ) -> Dataset:
        require_nonblank(verification_ref, "verification ref")
        dataset = await self._get_dataset(dataset_id)
        if dataset.status is DatasetStatus.BLOCKED:
            raise ConflictError(f"dataset '{dataset.name}' is blocked and cannot be verified")
        verified = Dataset(
            id=dataset.id,
            provider_id=dataset.provider_id,
            license_id=dataset.license_id,
            name=dataset.name,
            coverage=dataset.coverage,
            attribution=dataset.attribution,
            permitted_uses=dataset.permitted_uses,
            export_restrictions=dataset.export_restrictions,
            status=DatasetStatus.VERIFIED,
            verified_at=datetime.now(UTC),
            verification_ref=verification_ref.strip(),
            notes=notes or dataset.notes,
            source=dataset.source,
            created_at=dataset.created_at,
        )
        await self._repo.save_dataset(verified)
        return verified

    async def list_datasets(
        self,
        *,
        status: DatasetStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Paged[Dataset]:
        return await self._repo.list_datasets(status=status, limit=limit, offset=offset)

    async def compliance(
        self,
        dataset_id: DatasetId,
        *,
        purpose: DataUsePurpose = DataUsePurpose.INGEST,
    ) -> ComplianceProfile:
        return await self._load_compliance(dataset_id, purpose=purpose)

    async def assert_ingest_allowed(
        self, dataset_id: DatasetId, *, purpose: DataUsePurpose
    ) -> ComplianceProfile:
        profile = await self._load_compliance(dataset_id, purpose=purpose)
        if not profile.ingest_allowed:
            raise IngestBlockedError(profile.dataset_name, list(profile.blockers))
        return profile

    async def _load_compliance(
        self, dataset_id: DatasetId, *, purpose: DataUsePurpose
    ) -> ComplianceProfile:
        dataset = await self._get_dataset(dataset_id)
        provider = await self._repo.get_provider_by_id(dataset.provider_id)
        if provider is None:
            raise NotFoundError(f"provider '{dataset.provider_id}' not found")
        license_obj = await self._repo.get_license_by_id(dataset.license_id)
        if license_obj is None:
            raise NotFoundError(f"license '{dataset.license_id}' not found")
        return build_compliance_profile(
            license_obj=license_obj,
            provider=provider,
            dataset=dataset,
            purpose=purpose,
        )

    # --------------------------------------------------------------- lineage

    async def link_lineage(
        self,
        *,
        dataset_id: DatasetId,
        artifact_type: ArtifactType,
        artifact_ref: str,
        created_by: str = "system",
    ) -> LineageLink:
        artifact_ref = artifact_ref.strip()
        require_nonblank(artifact_ref, "artifact ref")
        dataset = await self._get_dataset(dataset_id)
        existing = await self._repo.get_lineage_by_ref(artifact_type, artifact_ref)
        if existing is not None:
            raise ConflictError(
                f"lineage binding for {artifact_type.value} '{artifact_ref}' already exists"
            )
        link = LineageLink(
            id=LineageId(),
            dataset_id=dataset.id,
            artifact_type=artifact_type,
            artifact_ref=artifact_ref,
            created_by=created_by,
            created_at=datetime.now(UTC),
        )
        await self._repo.save_lineage(link)
        return link

    async def register_raw_manifest(
        self,
        *,
        dataset_id: DatasetId,
        object_key: str,
        content_sha256: str,
        byte_size: int,
        media_type: str,
        acquired_at: datetime,
        provider_version: str,
        purpose: DataUsePurpose,
    ) -> RawManifest:
        await self.assert_ingest_allowed(dataset_id, purpose=purpose)
        if await self._repo.get_raw_manifest_by_key(object_key.strip()) is not None:
            raise ConflictError(f"raw object key '{object_key}' is already registered")
        manifest = RawManifest(
            id=LineageId(),
            dataset_id=dataset_id,
            object_key=object_key.strip(),
            content_sha256=content_sha256,
            byte_size=byte_size,
            media_type=media_type,
            acquired_at=acquired_at,
            provider_version=provider_version,
            purpose=purpose,
            source=None,
        )
        await self._repo.save_raw_manifest(manifest)
        return manifest

    async def list_lineage(
        self,
        *,
        dataset_id: DatasetId | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Paged[LineageLink]:
        if dataset_id is not None:
            await self._get_dataset(dataset_id)
        return await self._repo.list_lineage(dataset_id=dataset_id, limit=limit, offset=offset)

    # ---------------------------------------------------------------- helpers

    async def _get_provider(self, provider_id: ProviderId) -> Provider:
        provider = await self._repo.get_provider_by_id(provider_id)
        if provider is None:
            raise NotFoundError(f"provider '{provider_id}' not found")
        return provider

    async def _get_dataset(self, dataset_id: DatasetId) -> Dataset:
        dataset = await self._repo.get_dataset_by_id(dataset_id)
        if dataset is None:
            raise NotFoundError(f"dataset '{dataset_id}' not found")
        return dataset
