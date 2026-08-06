"""Player recommendation endpoints (FAZ 014).

Creates and retrieves player recommendation decisions via the composed
``DecisionService``. Every route sits behind the FAZ 013 token gate plus the
BC-1 tenant boundary; creation additionally requires an ``analyst``+ role
(lead/admin implied by the FAZ 014 hierarchy). Reads are scoped to the
requested tenant at the data-access layer (cross-tenant -> 404/empty).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status

from scout.api.deps import (
    CurrentUser,
    RootDep,
    SessionDep,
    TenantContextDep,
    authorize_token,
    require_any_role,
)
from scout.api.schemas import DecisionCreateRequest, DecisionResponse
from scout.application.decisions.service import (
    ClubNotFoundError,
    PlayerNotFoundError,
    RoleNotFoundError,
)
from scout.domain.decisions.entities import Decision, DecisionContext, DecisionOptions
from scout.features.auth.roles import ROLE_ANALYST
from scout.shared import ClubId, DecisionId, PlayerId, RoleId, TenantId

router = APIRouter(prefix="/decisions", tags=["decisions"])


def _to_response(decision: Decision) -> DecisionResponse:
    result = decision.result
    return DecisionResponse(
        id=decision.id.value,
        verdict=result.verdict.value,
        score=result.score,
        probability=result.probability,
        confidence=result.confidence,
        ci_low=result.ci_low,
        ci_high=result.ci_high,
        rules_component=result.rules_component,
        model_component=result.model_component,
        model_version=result.model_version,
        training_version=result.training_version,
        model_registry_id=result.model_registry_id,
        data_quality=result.data_quality,
        rationale=result.rationale,
        created_at=decision.created_at,
        evidence=[
            {
                "metric_key": e.metric_key,
                "value": e.value,
                "per90": e.per90,
                "percentile": e.percentile,
                "game_state": e.game_state,
                "opponent_quality_index": e.opponent_quality_index,
                "league_strength_index": e.league_strength_index,
                "reliability": e.reliability,
                "feature_importance": e.feature_importance,
                "explanation": e.explanation,
                "source": e.source,
                "version": e.version,
                "data_quality": e.data_quality,
            }
            for e in result.evidence
        ],
        transfer_fee_minor=decision.context.transfer_fee_minor,
        wage_weekly_minor=decision.context.wage_weekly_minor,
        budget_limit_minor=decision.context.budget_limit_minor,
        constraint_version=decision.context.constraint_version,
    )


@router.post("", response_model=DecisionResponse, status_code=status.HTTP_201_CREATED)
async def create_decision_endpoint(
    body: DecisionCreateRequest,
    user: Annotated[
        CurrentUser,
        Depends(require_any_role(ROLE_ANALYST)),
    ],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
) -> DecisionResponse:
    """Create a new player recommendation decision; analyst+ only."""
    tenant_id = TenantId(tenant.tenant_id)
    if idempotency_key:
        existing = await (
            await root.service(session, model_version=body.options.model_version)
        ).get_by_idempotency_key(idempotency_key, tenant_id=tenant_id)
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return _to_response(existing)
    service = await root.service(session, model_version=body.options.model_version)
    try:
        decision = await service.create(
            club_id=ClubId(body.club_id),
            player_id=PlayerId(body.player_id),
            role_id=RoleId(body.role_id),
            season=body.season,
            options=DecisionOptions(
                explain_llm=body.options.explain_llm,
                model_version=body.options.model_version,
                metric_version=body.options.metric_version,
                game_state_weights=dict(body.options.game_state_weights),
            ),
            context=DecisionContext(
                transfer_fee_minor=body.transfer_fee_minor,
                wage_weekly_minor=body.wage_weekly_minor,
                budget_limit_minor=body.budget_limit_minor,
                constraint_version=body.constraint_version,
            ),
            tenant_id=tenant_id,
            created_by=user.subject,
            idempotency_key=idempotency_key,
        )
    except (ClubNotFoundError, PlayerNotFoundError, RoleNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REFERENCED_ENTITY_NOT_FOUND", "detail": str(exc)},
        ) from None
    result = decision.result
    await root.audit(session).record(
        tenant_id=tenant_id,
        actor=user.subject,
        action="decision.created",
        entity_type="decision",
        entity_id=decision.id.value,
        after={
            "club_id": str(decision.club_id.value),
            "player_id": str(decision.player_id.value),
            "role_id": str(decision.role_id.value),
            "verdict": result.verdict.value,
            "score": result.score,
            "probability": result.probability,
            "confidence": result.confidence,
            "model_version": result.model_version,
            "data_quality": result.data_quality,
        },
    )
    return _to_response(decision)


@router.get("/{decision_id}", response_model=DecisionResponse)
async def get_decision(
    decision_id: UUID,
    user: Annotated[CurrentUser, Depends(authorize_token)],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
) -> DecisionResponse:
    """Get a decision scoped to the caller's tenant (cross-tenant -> 404)."""
    service = await root.service(session)
    decision = await service.get(DecisionId(decision_id), tenant_id=TenantId(tenant.tenant_id))
    if not decision:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DECISION_NOT_FOUND", "detail": f"Decision {decision_id} not found"},
        )
    return _to_response(decision)
