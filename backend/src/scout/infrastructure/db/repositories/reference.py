"""Reference-data repository (SQLAlchemy)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.domain.reference.entities import (
    Country,
    Federation,
    Position,
    PositionLine,
    PositionSide,
    ProviderName,
    ReferenceEntityType,
    Season,
    Stage,
    StageKind,
    Venue,
)
from scout.infrastructure.db import models
from scout.shared import (
    CompetitionId,
    CountryId,
    FederationId,
    PositionId,
    SeasonId,
    SourceVersion,
    StageId,
    VenueId,
)

_POSITION_LINES = {p.value: p for p in PositionLine}
_POSITION_SIDES = {s.value: s for s in PositionSide}
_STAGE_KINDS = {k.value: k for k in StageKind}
class SQLReferenceDataRepository:
    """FAZ 017 reference-universe reads: federations, countries, positions,
    venues, seasons, stages and provider-id mappings."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    # ------------------------------------------------------------- federations

    async def get_federation(self, federation_id: FederationId) -> Federation | None:
        row = await self._s.get(models.FederationRow, federation_id.value)
        return _to_federation(row) if row is not None else None

    async def list_federations(self) -> list[Federation]:
        rows = (
            await self._s.scalars(select(models.FederationRow).order_by(models.FederationRow.code))
        ).all()
        return [_to_federation(r) for r in rows]

    # ---------------------------------------------------------------- countries

    async def get_country(self, country_id: CountryId) -> Country | None:
        row = await self._s.get(models.CountryRow, country_id.value)
        return _to_country(row) if row is not None else None

    async def list_countries(self) -> list[Country]:
        rows = (
            await self._s.scalars(select(models.CountryRow).order_by(models.CountryRow.code))
        ).all()
        return [_to_country(r) for r in rows]

    # --------------------------------------------------------------- positions

    async def list_positions(self) -> list[Position]:
        rows = (
            await self._s.scalars(select(models.PositionRow).order_by(models.PositionRow.code))
        ).all()
        return [_to_position(r) for r in rows]

    async def get_position(self, position_id: PositionId) -> Position | None:
        row = await self._s.get(models.PositionRow, position_id.value)
        return _to_position(row) if row is not None else None

    # ------------------------------------------------------------------ venues

    async def list_venues(self) -> list[Venue]:
        rows = (await self._s.scalars(select(models.VenueRow).order_by(models.VenueRow.name))).all()
        return [_to_venue(r) for r in rows]

    # ----------------------------------------------------------- seasons/stages

    async def list_seasons(self, competition_id: CompetitionId | None = None) -> list[Season]:
        stmt = select(models.SeasonRow)
        if competition_id is not None:
            stmt = stmt.where(models.SeasonRow.competition_id == competition_id.value)
        rows = (await self._s.scalars(stmt.order_by(models.SeasonRow.season_year.desc()))).all()
        return [_to_season(r) for r in rows]

    async def list_stages(self, season_id: SeasonId) -> list[Stage]:
        rows = (
            await self._s.scalars(
                select(models.StageRow)
                .where(models.StageRow.season_id == season_id.value)
                .order_by(models.StageRow.stage_order)
            )
        ).all()
        return [_to_stage(r) for r in rows]

    # ------------------------------------------------------------ provider ids

    async def get_provider_key(
        self,
        entity_type: ReferenceEntityType,
        entity_id: uuid.UUID,
        provider: ProviderName,
    ) -> str | None:
        row = (
            await self._s.scalars(
                select(models.ProviderIdRow).where(
                    models.ProviderIdRow.entity_type == entity_type.value,
                    models.ProviderIdRow.entity_id == entity_id,
                    models.ProviderIdRow.provider == provider.value,
                )
            )
        ).first()
        return row.provider_key if row is not None else None

    async def resolve_entity_by_provider_key(
        self,
        provider: ProviderName,
        entity_type: ReferenceEntityType,
        provider_key: str,
    ) -> uuid.UUID | None:
        row = (
            await self._s.scalars(
                select(models.ProviderIdRow).where(
                    models.ProviderIdRow.provider == provider.value,
                    models.ProviderIdRow.entity_type == entity_type.value,
                    models.ProviderIdRow.provider_key == provider_key,
                )
            )
        ).first()
        return row.entity_id if row is not None else None


# ---------------------------------------------------------------- helpers


def _to_federation(row: models.FederationRow) -> Federation:
    return Federation(
        id=FederationId(row.id),
        code=row.code,
        name=row.name,
        kind=row.kind,  # type: ignore[arg-type]
        parent_id=FederationId(row.parent_id) if row.parent_id else None,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_country(row: models.CountryRow) -> Country:
    return Country(
        id=CountryId(row.id),
        code=row.code,
        name=row.name,
        federation_id=FederationId(row.federation_id) if row.federation_id else None,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_position(row: models.PositionRow) -> Position:
    return Position(
        id=PositionId(row.id),
        code=row.code,
        name=row.name,
        line=_POSITION_LINES[row.line],
        side=_POSITION_SIDES[row.side],
        description=row.description,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_venue(row: models.VenueRow) -> Venue:
    return Venue(
        id=VenueId(row.id),
        name=row.name,
        city=row.city,
        country_id=CountryId(row.country_id) if row.country_id else None,
        capacity=row.capacity,
        is_neutral=row.is_neutral,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_season(row: models.SeasonRow) -> Season:
    return Season(
        id=SeasonId(row.id),
        competition_id=CompetitionId(row.competition_id),
        season_year=row.season_year,
        name=row.name,
        start_date=row.start_date.date() if row.start_date else None,
        end_date=row.end_date.date() if row.end_date else None,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_stage(row: models.StageRow) -> Stage:
    return Stage(
        id=StageId(row.id),
        season_id=SeasonId(row.season_id),
        name=row.name,
        kind=_STAGE_KINDS[row.kind],
        stage_order=row.stage_order,
        source=SourceVersion(source=row.source, version=row.version),
    )


# ---------------------------------------------------------------- player identity (FAZ 018)


