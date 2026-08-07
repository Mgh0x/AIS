"""Metric repository (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import MetricRepository
from scout.domain.metrics.envelope import (
    ContextualMetric,
    DataQualityGrade,
    GameState,
    MetricBundle,
    PercentileAnchors,
)
from scout.infrastructure.db import models
from scout.shared import CompetitionId, PlayerId, SourceVersion

_GAME_STATES = {g.value: g for g in GameState}


class SQLMetricRepository(MetricRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def load_bundle(
        self,
        player_id: PlayerId,
        season: int,
        competition_id: CompetitionId | None = None,
        metric_version: str = "1",
    ) -> MetricBundle:
        conditions = [
            models.PlayerSeasonMetricRow.player_id == player_id.value,
            models.PlayerSeasonMetricRow.season == season,
            models.PlayerSeasonMetricRow.version == metric_version,
        ]
        if competition_id is not None:
            conditions.append(models.PlayerSeasonMetricRow.competition_id == competition_id.value)
        stmt = select(models.PlayerSeasonMetricRow).where(*conditions)
        rows = (await self._s.scalars(stmt)).all()
        anchors = await self._anchors()
        metrics = [_to_contextual_metric(r) for r in rows]
        return MetricBundle(player_id=player_id, season=season, metrics=metrics, anchors=anchors)

    async def _anchors(self) -> dict[str, PercentileAnchors]:
        defs = (await self._s.scalars(select(models.MetricDefinitionRow))).all()
        out: dict[str, PercentileAnchors] = {}
        for d in defs:
            if not d.anchors:
                continue
            raw_points = d.anchors.get("points")
            if not isinstance(raw_points, list):
                continue
            points: list[tuple[float, float]] = []
            for item in raw_points:
                if not isinstance(item, (list, tuple)) or len(item) < 2:
                    continue
                q, v = item[0], item[1]
                if isinstance(q, (int, float, str)) and isinstance(v, (int, float, str)):
                    points.append((float(q), float(v)))
            if not points:
                continue
            out[d.metric_key] = PercentileAnchors(
                metric_key=d.metric_key,
                points=tuple(points),
            )
        return out


def _to_contextual_metric(row: models.PlayerSeasonMetricRow) -> ContextualMetric:
    return ContextualMetric(
        metric_key=row.metric_key,
        value=row.value,
        per90=row.per90,
        minutes=row.minutes,
        samples=row.samples,
        game_state=_GAME_STATES[row.game_state],
        opponent_quality_index=row.opponent_quality_index,
        league_strength_index=row.league_strength_index,
        reliability=row.reliability,
        confidence=row.confidence,
        ci_low=max(0.0, row.per90 - row.deviation),
        ci_high=row.per90 + row.deviation,
        data_quality=DataQualityGrade(row.data_quality),
        source=SourceVersion(source=row.source, version=row.version),
    )
