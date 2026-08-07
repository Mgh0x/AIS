"""Competition and league-strength repositories (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import CompetitionRepository, LeagueStrengthRepository
from scout.domain.competitions.entities import Competition, LeagueStrength
from scout.domain.reference.entities import Gender
from scout.infrastructure.db import models
from scout.shared import CompetitionId, FederationId, SourceVersion


class SQLCompetitionRepository(CompetitionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, competition_id: CompetitionId) -> Competition | None:
        row = await self._s.get(models.CompetitionRow, competition_id.value)
        if row is None:
            return None
        return Competition(
            id=CompetitionId(row.id),
            name=row.name,
            country=row.country,
            tier=row.tier,
            domain=row.domain,
            federation_id=FederationId(row.federation_id) if row.federation_id else None,
            gender=Gender(row.gender),
            source=SourceVersion(source=row.source, version=row.version),
        )


class SQLLeagueStrengthRepository(LeagueStrengthRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, competition_id: CompetitionId, season: int) -> LeagueStrength | None:
        stmt = (
            select(models.LeagueStrengthRow)
            .where(
                models.LeagueStrengthRow.competition_id == competition_id.value,
                models.LeagueStrengthRow.season == season,
            )
            .order_by(models.LeagueStrengthRow.version.desc())
            .limit(1)
        )
        row = (await self._s.scalars(stmt)).first()
        if row is None:
            return None
        return LeagueStrength(
            competition_id=CompetitionId(row.competition_id),
            season=row.season,
            index=row.index,
            methodology=row.methodology,
        )


