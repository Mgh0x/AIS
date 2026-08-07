"""Provenance repository (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import Paged
from scout.application.provenance import ProvenanceRepository
from scout.domain.provenance import (
    ArtifactType,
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
)
from scout.infrastructure.db import models
from scout.shared import DatasetId, LicenseId, LineageId, ProviderId, SourceVersion

_LICENSE_FAMILIES = {f.value: f for f in LicenseFamily}
_PROVIDER_KINDS = {k.value: k for k in ProviderKind}
_VERIFICATIONS = {v.value: v for v in VerificationStatus}
_DATASET_STATUSES = {s.value: s for s in DatasetStatus}
_ARTIFACT_TYPES = {a.value: a for a in ArtifactType}


class SQLProvenanceRepository(ProvenanceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    # -------------------------------------------------------------- licenses

    async def save_license(self, license_obj: License) -> None:
        src = license_obj.source
        row = await self._s.get(models.LicenseRow, license_obj.id.value)
        if row is None:
            row = models.LicenseRow(
                id=license_obj.id.value,
                source=src.source if src is not None else "registry",
                version=src.version if src is not None else "1",
            )
            self._s.add(row)
        row.code = license_obj.code
        row.name = license_obj.name
        row.family = license_obj.family.value
        row.attribution_required = license_obj.attribution_required
        row.commercial_allowed = license_obj.commercial_allowed
        row.redistribution_allowed = license_obj.redistribution_allowed
        row.share_alike = license_obj.share_alike
        row.ai_training_allowed = license_obj.ai_training_allowed
        row.open_definition_conformant = license_obj.open_definition_conformant
        row.url = license_obj.url
        row.notes = license_obj.notes
        await self._s.flush()

    async def get_license_by_id(self, license_id: LicenseId) -> License | None:
        row = await self._s.get(models.LicenseRow, license_id.value)
        return _to_license(row) if row is not None else None

    async def get_license_by_code(self, code: str) -> License | None:
        row = (
            await self._s.scalars(select(models.LicenseRow).where(models.LicenseRow.code == code))
        ).first()
        return _to_license(row) if row is not None else None

    async def list_licenses(self, *, limit: int, offset: int) -> Paged[License]:
        stmt = select(models.LicenseRow)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(stmt.order_by(models.LicenseRow.code).limit(limit).offset(offset))
        ).all()
        return Paged(
            items=[_to_license(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    # ------------------------------------------------------------- providers

    async def save_provider(self, provider: Provider) -> None:
        src = provider.source
        row = await self._s.get(models.ProviderRow, provider.id.value)
        if row is None:
            row = models.ProviderRow(
                id=provider.id.value,
                source=src.source if src is not None else "registry",
                version=src.version if src is not None else "1",
            )
            self._s.add(row)
        row.name = provider.name
        row.kind = provider.kind.value
        row.canonical_url = provider.canonical_url
        row.verification = provider.verification.value
        row.contact_email = provider.contact_email
        row.verified_at = provider.verified_at
        row.verification_ref = provider.verification_ref
        row.notes = provider.notes
        await self._s.flush()

    async def get_provider_by_id(self, provider_id: ProviderId) -> Provider | None:
        row = await self._s.get(models.ProviderRow, provider_id.value)
        return _to_provider(row) if row is not None else None

    async def get_provider_by_name(self, name: str) -> Provider | None:
        row = (
            await self._s.scalars(select(models.ProviderRow).where(models.ProviderRow.name == name))
        ).first()
        return _to_provider(row) if row is not None else None

    async def list_providers(
        self,
        *,
        verification: VerificationStatus | None,
        limit: int,
        offset: int,
    ) -> Paged[Provider]:
        stmt = select(models.ProviderRow)
        if verification is not None:
            stmt = stmt.where(models.ProviderRow.verification == verification.value)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.ProviderRow.name).limit(limit).offset(offset)
            )
        ).all()
        return Paged(
            items=[_to_provider(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    # -------------------------------------------------------------- datasets

    async def save_dataset(self, dataset: Dataset) -> None:
        src = dataset.source
        row = await self._s.get(models.DatasetRow, dataset.id.value)
        if row is None:
            row = models.DatasetRow(
                id=dataset.id.value,
                source=src.source if src is not None else "registry",
                version=src.version if src is not None else "1",
            )
            self._s.add(row)
        row.provider_id = dataset.provider_id.value
        row.license_id = dataset.license_id.value
        row.name = dataset.name
        row.coverage = dataset.coverage
        row.attribution = dataset.attribution
        row.permitted_uses = dataset.permitted_uses
        row.export_restrictions = dataset.export_restrictions
        row.status = dataset.status.value
        row.verified_at = dataset.verified_at
        row.verification_ref = dataset.verification_ref
        row.notes = dataset.notes
        await self._s.flush()

    async def get_dataset_by_id(self, dataset_id: DatasetId) -> Dataset | None:
        row = await self._s.get(models.DatasetRow, dataset_id.value)
        return _to_dataset(row) if row is not None else None

    async def get_dataset_by_name(self, name: str) -> Dataset | None:
        row = (
            await self._s.scalars(select(models.DatasetRow).where(models.DatasetRow.name == name))
        ).first()
        return _to_dataset(row) if row is not None else None

    async def list_datasets(
        self,
        *,
        status: DatasetStatus | None,
        limit: int,
        offset: int,
    ) -> Paged[Dataset]:
        stmt = select(models.DatasetRow)
        if status is not None:
            stmt = stmt.where(models.DatasetRow.status == status.value)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(stmt.order_by(models.DatasetRow.name).limit(limit).offset(offset))
        ).all()
        return Paged(
            items=[_to_dataset(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    # --------------------------------------------------------------- lineage

    async def save_lineage(self, link: LineageLink) -> None:
        row = await self._s.get(models.LineageRow, link.id.value)
        if row is None:
            row = models.LineageRow(
                id=link.id.value,
                source="registry",
                version="1",
            )
            self._s.add(row)
        row.dataset_id = link.dataset_id.value
        row.artifact_type = link.artifact_type.value
        row.artifact_ref = link.artifact_ref
        row.created_by = link.created_by
        await self._s.flush()

    async def save_raw_manifest(self, manifest: RawManifest) -> None:
        row = await self._s.get(models.RawManifestRow, manifest.id.value)
        if row is not None:
            raise ValueError("raw manifests are immutable")
        row = models.RawManifestRow(
            id=manifest.id.value,
            dataset_id=manifest.dataset_id.value,
            object_key=manifest.object_key,
            content_sha256=manifest.content_sha256,
            byte_size=manifest.byte_size,
            media_type=manifest.media_type,
            acquired_at=manifest.acquired_at,
            provider_version=manifest.provider_version,
            purpose=manifest.purpose.value,
            immutable=True,
            source=manifest.source.source if manifest.source else "raw-manifest",
            version=manifest.source.version if manifest.source else "1",
        )
        self._s.add(row)
        await self._s.flush()

    async def get_raw_manifest_by_key(self, object_key: str) -> RawManifest | None:
        row = (
            await self._s.scalars(
                select(models.RawManifestRow).where(models.RawManifestRow.object_key == object_key)
            )
        ).first()
        return _to_raw_manifest(row) if row is not None else None

    async def get_lineage_by_ref(
        self, artifact_type: ArtifactType, artifact_ref: str
    ) -> LineageLink | None:
        row = (
            await self._s.scalars(
                select(models.LineageRow).where(
                    models.LineageRow.artifact_type == artifact_type.value,
                    models.LineageRow.artifact_ref == artifact_ref,
                )
            )
        ).first()
        return _to_lineage(row) if row is not None else None

    async def list_lineage(
        self,
        *,
        dataset_id: DatasetId | None,
        limit: int,
        offset: int,
    ) -> Paged[LineageLink]:
        stmt = select(models.LineageRow)
        if dataset_id is not None:
            stmt = stmt.where(models.LineageRow.dataset_id == dataset_id.value)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.LineageRow.created_at.desc()).limit(limit).offset(offset)
            )
        ).all()
        return Paged(
            items=[_to_lineage(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )


# ---------------------------------------------------------------- reference data (FAZ 017)


def _to_license(row: models.LicenseRow) -> License:
    return License(
        id=LicenseId(row.id),
        code=row.code,
        name=row.name,
        family=_LICENSE_FAMILIES[row.family],
        attribution_required=row.attribution_required,
        commercial_allowed=row.commercial_allowed,
        redistribution_allowed=row.redistribution_allowed,
        share_alike=row.share_alike,
        ai_training_allowed=row.ai_training_allowed,
        open_definition_conformant=row.open_definition_conformant,
        url=row.url,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )


def _to_provider(row: models.ProviderRow) -> Provider:
    return Provider(
        id=ProviderId(row.id),
        name=row.name,
        kind=_PROVIDER_KINDS[row.kind],
        canonical_url=row.canonical_url,
        verification=_VERIFICATIONS[row.verification],
        contact_email=row.contact_email,
        verified_at=row.verified_at,
        verification_ref=row.verification_ref,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )


def _to_dataset(row: models.DatasetRow) -> Dataset:
    return Dataset(
        id=DatasetId(row.id),
        provider_id=ProviderId(row.provider_id),
        license_id=LicenseId(row.license_id),
        name=row.name,
        coverage=row.coverage,
        attribution=row.attribution,
        permitted_uses=row.permitted_uses,
        export_restrictions=row.export_restrictions,
        status=_DATASET_STATUSES[row.status],
        verified_at=row.verified_at,
        verification_ref=row.verification_ref,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )


def _to_lineage(row: models.LineageRow) -> LineageLink:
    return LineageLink(
        id=LineageId(row.id),
        dataset_id=DatasetId(row.dataset_id),
        artifact_type=_ARTIFACT_TYPES[row.artifact_type],
        artifact_ref=row.artifact_ref,
        created_by=row.created_by,
        created_at=row.created_at,
    )


def _to_raw_manifest(row: models.RawManifestRow) -> RawManifest:
    return RawManifest(
        id=LineageId(row.id),
        dataset_id=DatasetId(row.dataset_id),
        object_key=row.object_key,
        content_sha256=row.content_sha256,
        byte_size=row.byte_size,
        media_type=row.media_type,
        acquired_at=row.acquired_at,
        provider_version=row.provider_version,
        purpose=DataUsePurpose(row.purpose),
        immutable=row.immutable,
        source=SourceVersion(source=row.source, version=row.version),
    )
