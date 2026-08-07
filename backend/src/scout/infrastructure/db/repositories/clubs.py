"""Club repository (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import ClubRepository
from scout.domain.clubs.entities import Club
from scout.infrastructure.db import models
from scout.shared import ClubId, CompetitionId, CountryId, SourceVersion, VenueId


class SQLClubRepository(ClubRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, club_id: ClubId) -> Club | None:
        row = await self._s.get(models.ClubRow, club_id.value)
        if row is None:
            return None
        return Club(
            id=ClubId(row.id),
            name=row.name,
            short_code=row.short_code,
            country=row.country,
            competition_id=CompetitionId(row.competition_id) if row.competition_id else None,
            tactical_system=row.tactical_system,
            budget_minor=row.budget_minor,
            venue_id=VenueId(row.venue_id) if row.venue_id else None,
            country_id=CountryId(row.country_id) if row.country_id else None,
            founded_year=row.founded_year,
            is_national=row.is_national,
            source=SourceVersion(source=row.source, version=row.version),
        )


