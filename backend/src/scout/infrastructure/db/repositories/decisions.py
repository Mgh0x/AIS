"""Decision repository (SQLAlchemy)."""

from __future__ import annotations

import builtins
import uuid
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import DecisionRepository, Paged
from scout.domain.decisions.entities import (
    Decision,
    DecisionContext,
    DecisionScoreResult,
    DecisionStatus,
    EvidenceItem,
    Verdict,
)
from scout.infrastructure.db import models
from scout.shared import ClubId, DecisionId, PlayerId, RoleId, TenantId

_VERDICTS = {v.value: v for v in Verdict}
_DECISION_STATUSES = {s.value: s for s in DecisionStatus}
class SQLDecisionRepository(DecisionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def save(self, decision: Decision) -> None:
        if decision.tenant_id is None:
            raise ValueError("decision tenant_id is mandatory")
        r = decision.result
        row = models.DecisionRow(
            id=decision.id.value,
            tenant_id=str(decision.tenant_id.value),
            club_id=decision.club_id.value,
            player_id=decision.player_id.value,
            role_id=decision.role_id.value,
            model_registry_id=r.model_registry_id,
            transfer_fee_minor=decision.context.transfer_fee_minor,
            wage_weekly_minor=decision.context.wage_weekly_minor,
            budget_limit_minor=decision.context.budget_limit_minor,
            constraint_version=decision.context.constraint_version,
            idempotency_key=decision.idempotency_key,
            verdict=r.verdict.value,
            score=r.score,
            probability=r.probability,
            confidence=r.confidence,
            ci_low=r.ci_low,
            ci_high=r.ci_high,
            rules_component=r.rules_component,
            model_component=r.model_component,
            model_version=r.model_version,
            training_version=r.training_version,
            data_quality=r.data_quality,
            rationale=r.rationale,
            created_by=decision.created_by,
            status=decision.status.value,
            created_at=decision.created_at,
            source=decision.source,
            version=decision.version,
        )
        self._s.add(row)
        await self._s.flush()
        for ev in r.evidence:
            self._s.add(
                models.DecisionEvidenceRow(
                    decision_id=row.id,
                    metric_key=ev.metric_key,
                    value=ev.value,
                    per90=ev.per90,
                    percentile=ev.percentile,
                    game_state=ev.game_state,
                    opponent_quality_index=ev.opponent_quality_index,
                    league_strength_index=ev.league_strength_index,
                    reliability=ev.reliability,
                    feature_importance=ev.feature_importance,
                    explanation=ev.explanation,
                    source=ev.source,
                    version=ev.version,
                    data_quality=ev.data_quality,
                )
            )

    async def get(self, decision_id: DecisionId, *, tenant_id: TenantId) -> Decision | None:
        row = await self._s.get(models.DecisionRow, decision_id.value)
        if row is None or row.tenant_id != str(tenant_id.value):
            return None
        evidence = await self._load_evidence(row.id)
        return _to_decision(row, evidence)

    async def get_by_idempotency_key(self, key: str, *, tenant_id: TenantId) -> Decision | None:
        row = (
            await self._s.scalars(
                select(models.DecisionRow).where(
                    models.DecisionRow.tenant_id == str(tenant_id.value),
                    models.DecisionRow.idempotency_key == key,
                )
            )
        ).first()
        if row is None:
            return None
        return _to_decision(row, await self._load_evidence(row.id))

    async def list(
        self,
        *,
        tenant_id: TenantId,
        club_id: ClubId | None = None,
        player_id: PlayerId | None = None,
        role_id: RoleId | None = None,
        model_version: str | None = None,
        verdict: str | None = None,
        limit: int,
        offset: int,
    ) -> Paged[Decision]:
        stmt = select(models.DecisionRow).where(
            models.DecisionRow.tenant_id == str(tenant_id.value)
        )
        if club_id is not None:
            stmt = stmt.where(models.DecisionRow.club_id == club_id.value)
        if player_id is not None:
            stmt = stmt.where(models.DecisionRow.player_id == player_id.value)
        if role_id is not None:
            stmt = stmt.where(models.DecisionRow.role_id == role_id.value)
        if model_version is not None:
            stmt = stmt.where(models.DecisionRow.model_version == model_version)
        if verdict is not None:
            stmt = stmt.where(models.DecisionRow.verdict == verdict)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self._s.scalar(count_stmt)) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.DecisionRow.created_at.desc()).limit(limit).offset(offset)
            )
        ).all()
        # Batch-load evidence for the whole page in one query instead of one
        # query per decision (previously N+1 on every decision listing).
        evidence_by_decision: dict[uuid.UUID, builtins.list[EvidenceItem]] = defaultdict(list)
        if rows:
            ev_rows = (
                await self._s.scalars(
                    select(models.DecisionEvidenceRow)
                    .where(models.DecisionEvidenceRow.decision_id.in_([row.id for row in rows]))
                    .order_by(models.DecisionEvidenceRow.feature_importance.desc())
                )
            ).all()
            for e in ev_rows:
                evidence_by_decision[e.decision_id].append(_to_evidence_item(e))
        items = [_to_decision(row, evidence_by_decision.get(row.id, [])) for row in rows]
        return Paged(
            items=items,
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    async def _load_evidence(self, decision_id: uuid.UUID) -> builtins.list[EvidenceItem]:
        ev_rows = (
            await self._s.scalars(
                select(models.DecisionEvidenceRow)
                .where(models.DecisionEvidenceRow.decision_id == decision_id)
                .order_by(models.DecisionEvidenceRow.feature_importance.desc())
            )
        ).all()
        return [_to_evidence_item(e) for e in ev_rows]


def _to_evidence_item(e: models.DecisionEvidenceRow) -> EvidenceItem:
    return EvidenceItem(
        metric_key=e.metric_key,
        value=e.value,
        per90=e.per90,
        percentile=e.percentile,
        game_state=e.game_state,
        opponent_quality_index=e.opponent_quality_index,
        league_strength_index=e.league_strength_index,
        reliability=e.reliability,
        feature_importance=e.feature_importance,
        explanation=e.explanation,
        source=e.source,
        version=e.version,
        data_quality=e.data_quality,
    )


def _to_decision(row: models.DecisionRow, evidence: list[EvidenceItem]) -> Decision:
    result = DecisionScoreResult(
        verdict=_VERDICTS[row.verdict],
        score=row.score,
        probability=row.probability,
        confidence=row.confidence,
        ci_low=row.ci_low,
        ci_high=row.ci_high,
        rules_component=row.rules_component,
        model_component=row.model_component,
        model_version=row.model_version,
        training_version=row.training_version,
        data_quality=row.data_quality,
        evidence=tuple(evidence),
        rationale=row.rationale,
        model_registry_id=row.model_registry_id,
    )
    return Decision(
        id=DecisionId(row.id),
        club_id=ClubId(row.club_id),
        player_id=PlayerId(row.player_id),
        role_id=RoleId(row.role_id),
        result=result,
        context=DecisionContext(
            transfer_fee_minor=row.transfer_fee_minor,
            wage_weekly_minor=row.wage_weekly_minor,
            budget_limit_minor=row.budget_limit_minor,
            constraint_version=row.constraint_version,
        ),
        idempotency_key=row.idempotency_key,
        tenant_id=TenantId(row.tenant_id),
        status=_DECISION_STATUSES[row.status],
        created_by=row.created_by,
        created_at=row.created_at,
        source=row.source,
        version=row.version,
    )


