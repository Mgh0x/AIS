"""Ingestion repository (SQLAlchemy) — runs + capability declarations."""

from __future__ import annotations

import uuid

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ingestion import IngestionRepository
from scout.domain.ingestion import (
    AvailabilityStatus,
    CapabilityDeclaration,
    DataCapability,
    IngestionRun,
    IngestionState,
)
from scout.domain.provenance import DataUsePurpose
from scout.infrastructure.db import models
from scout.shared import CompetitionId, DatasetId, SeasonId, SourceVersion

_STATES = {s.value: s for s in IngestionState}
_PURPOSES = {p.value: p for p in DataUsePurpose}
_CAPABILITIES = {c.value: c for c in DataCapability}
_STATUSES = {s.value: s for s in AvailabilityStatus}


class SQLIngestionRepository(IngestionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    # --------------------------------------------------------------- runs

    async def save_run(self, run: IngestionRun) -> None:
        # One row per (dataset_id, object_key) — the run_key identity. A
        # re-ingest updates the existing row in place rather than creating a
        # second run, so the ledger always holds the latest attempt.
        row = (
            await self._s.scalars(
                select(models.IngestionRunRow).where(
                    models.IngestionRunRow.dataset_id == run.dataset_id.value,
                    models.IngestionRunRow.object_key == run.object_key,
                )
            )
        ).first()
        if row is None:
            row = models.IngestionRunRow(id=run.id)
            self._s.add(row)
        row.dataset_id = run.dataset_id.value
        row.object_key = run.object_key
        row.state = run.state.value
        row.purpose = run.purpose.value
        row.content_sha256 = run.content_sha256
        row.byte_size = run.byte_size
        row.media_type = run.media_type
        row.provider_version = run.provider_version
        row.resource_ref = run.resource_ref
        row.error_message = run.error_message
        row.warning = run.warning
        row.note = run.note
        row.acquired_at = run.acquired_at
        row.source = run.source.source if run.source else "ingestion-service"
        row.version = run.source.version if run.source else "1"
        await self._s.flush()

    async def get_run_by_key(self, dataset_id: DatasetId, object_key: str) -> IngestionRun | None:
        row = (
            await self._s.scalars(
                select(models.IngestionRunRow).where(
                    models.IngestionRunRow.dataset_id == dataset_id.value,
                    models.IngestionRunRow.object_key == object_key,
                )
            )
        ).first()
        return _to_run(row) if row is not None else None

    # -------------------------------------------------------- capabilities

    async def save_capability(self, declaration: CapabilityDeclaration) -> None:
        conditions = _capability_scope_conditions(declaration)
        row = (
            await self._s.scalars(select(models.DatasetCapabilityRow).where(*conditions))
        ).first()
        if row is None:
            row = models.DatasetCapabilityRow()
            self._s.add(row)
        row.dataset_id = declaration.dataset_id.value
        row.capability = declaration.capability.value
        row.status = declaration.status.value
        row.count = declaration.count
        row.competition_id = _uuid_or_none(declaration.competition_id)
        row.season_id = _uuid_or_none(declaration.season_id)
        row.notes = declaration.notes
        await self._s.flush()

    async def get_capability(
        self,
        *,
        dataset_id: DatasetId,
        capability: DataCapability,
        competition_id: CompetitionId | None,
        season_id: SeasonId | None,
    ) -> CapabilityDeclaration | None:
        conditions: list[ColumnElement[bool]] = [
            models.DatasetCapabilityRow.dataset_id == dataset_id.value,
            models.DatasetCapabilityRow.capability == capability.value,
        ]
        if competition_id is None:
            conditions.append(models.DatasetCapabilityRow.competition_id.is_(None))
        else:
            conditions.append(models.DatasetCapabilityRow.competition_id == competition_id.value)
        if season_id is None:
            conditions.append(models.DatasetCapabilityRow.season_id.is_(None))
        else:
            conditions.append(models.DatasetCapabilityRow.season_id == season_id.value)
        row = (
            await self._s.scalars(select(models.DatasetCapabilityRow).where(*conditions))
        ).first()
        return _to_declaration(row) if row is not None else None

    async def list_capabilities(self, dataset_id: DatasetId) -> list[CapabilityDeclaration]:
        rows = (
            await self._s.scalars(
                select(models.DatasetCapabilityRow)
                .where(models.DatasetCapabilityRow.dataset_id == dataset_id.value)
                .order_by(models.DatasetCapabilityRow.capability)
            )
        ).all()
        return [_to_declaration(r) for r in rows]


# ------------------------------------------------------------------ mappers


def _capability_scope_conditions(
    declaration: CapabilityDeclaration,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [
        models.DatasetCapabilityRow.dataset_id == declaration.dataset_id.value,
        models.DatasetCapabilityRow.capability == declaration.capability.value,
    ]
    if declaration.competition_id is None:
        conditions.append(models.DatasetCapabilityRow.competition_id.is_(None))
    else:
        conditions.append(
            models.DatasetCapabilityRow.competition_id == declaration.competition_id.value
        )
    if declaration.season_id is None:
        conditions.append(models.DatasetCapabilityRow.season_id.is_(None))
    else:
        conditions.append(models.DatasetCapabilityRow.season_id == declaration.season_id.value)
    return conditions


def _uuid_or_none(identifier: CompetitionId | SeasonId | None) -> uuid.UUID | None:
    return identifier.value if identifier is not None else None


def _to_run(row: models.IngestionRunRow) -> IngestionRun:
    return IngestionRun(
        id=str(row.id),
        dataset_id=DatasetId(row.dataset_id),
        object_key=row.object_key,
        state=_STATES[row.state],
        purpose=_PURPOSES[row.purpose],
        content_sha256=row.content_sha256,
        byte_size=row.byte_size,
        media_type=row.media_type,
        provider_version=row.provider_version,
        resource_ref=row.resource_ref,
        error_message=row.error_message,
        warning=row.warning,
        note=row.note,
        acquired_at=row.acquired_at,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_declaration(row: models.DatasetCapabilityRow) -> CapabilityDeclaration:
    return CapabilityDeclaration(
        dataset_id=DatasetId(row.dataset_id),
        capability=_CAPABILITIES[row.capability],
        status=_STATUSES[row.status],
        count=row.count,
        competition_id=CompetitionId(row.competition_id) if row.competition_id else None,
        season_id=SeasonId(row.season_id) if row.season_id else None,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )
