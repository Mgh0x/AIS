"""Player repository (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import Paged, PlayerRepository
from scout.domain.clubs.entities import Player, PlayerStatus
from scout.infrastructure.db import models
from scout.shared import CompetitionId, PlayerId, SourceVersion


class SQLPlayerRepository(PlayerRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, player_id: PlayerId) -> Player | None:
        row = await self._s.get(models.PlayerRow, player_id.value)
        if row is None:
            return None
        return _to_player(row)

    async def list(
        self,
        *,
        q: str | None = None,
        competition_id: CompetitionId | None = None,
        position: str | None = None,
        status: PlayerStatus | None = None,
        limit: int,
        offset: int,
    ) -> Paged[Player]:
        stmt = select(models.PlayerRow)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(
                or_(
                    models.PlayerRow.full_name.ilike(like),
                    models.PlayerRow.nationality.ilike(like),
                )
            )
        if position:
            stmt = stmt.where(models.PlayerRow.position == position)
        if status:
            stmt = stmt.where(models.PlayerRow.status == status.value)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self._s.scalar(count_stmt)) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.PlayerRow.full_name).limit(limit).offset(offset)
            )
        ).all()
        return Paged(
            items=[_to_player(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )


def _to_player(row: models.PlayerRow) -> Player:
    return Player(
        id=PlayerId(row.id),
        full_name=row.full_name,
        birth_date=row.birth_date.date(),
        nationality=row.nationality,
        preferred_foot=row.preferred_foot,
        position=row.position,
        market_value_minor=row.market_value_minor,
        contract_until=row.contract_until.date() if row.contract_until else None,
        status=PlayerStatus(row.status),
        source=SourceVersion(source=row.source, version=row.version),
        duplicate_of=PlayerId(row.duplicate_of) if row.duplicate_of else None,
    )


