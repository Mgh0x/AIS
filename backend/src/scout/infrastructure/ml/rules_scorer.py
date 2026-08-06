"""Deterministic role-fit rules scorer.

Implements the explainable component of the hybrid engine. A player is scored
against a *role* using versioned norm anchors (relative ranking), never raw
averages. The model component (which uses game-state-weighted features) is
deliberately independent; their agreement modulates final confidence.
"""

from __future__ import annotations

from scout.application.ml_ports import (
    RequirementScore,
    RulesCheckResult,
)
from scout.domain.metrics.envelope import (
    DEFAULT_GAME_STATE_WEIGHTS,
    GameState,
    MetricBundle,
)
from scout.domain.roles.entities import RequirementDirection, Role


class RoleRulesScorer:
    """RulesScorer implementation — game-state-coalesced percentile role-fit."""

    def __init__(self, state_weights: dict[GameState, float] | None = None) -> None:
        self._state_weights = state_weights or {
            GameState(k): v for k, v in DEFAULT_GAME_STATE_WEIGHTS.items()
        }

    def score(self, role: Role, bundle: MetricBundle) -> RulesCheckResult:
        total_weight = sum(r.weight for r in role.requirements)
        contributions: list[RequirementScore] = []
        covered = 0.0
        missing: list[str] = []

        for req in role.requirements:
            anchors = bundle.anchors.get(req.metric_key)
            try:
                metric = bundle.coalesced(req.metric_key, self._state_weights)
            except KeyError:
                missing.append(req.metric_key)
                continue

            percentile = anchors.percentile_of(metric.per90) if anchors else 0.5
            adjusted = (
                percentile
                if req.direction == RequirementDirection.HIGHER_IS_BETTER
                else 1.0 - percentile
            )
            if req.target > 0.0:
                target_fit = (
                    metric.per90 / req.target
                    if req.direction == RequirementDirection.HIGHER_IS_BETTER
                    else req.target / max(metric.per90, 1e-9)
                )
                adjusted = min(adjusted, max(0.0, min(1.0, target_fit)))
            contribution = adjusted * req.weight
            covered += req.weight
            contributions.append(
                RequirementScore(
                    metric_key=req.metric_key,
                    weight=req.weight,
                    percentile=adjusted,
                    contribution=contribution,
                    explanation=(
                        f"{req.semantics}: {adjusted:.0%} adjusted percentile "
                        f"(p{round(adjusted * 100)} vs versioned league norms), "
                        f"reliability {metric.reliability:.2f}."
                    ),
                )
            )

        score = sum(c.contribution for c in contributions)
        if total_weight <= 0.0:
            score = 0.0
        score = max(0.0, min(1.0, score))

        return RulesCheckResult(
            score=score,
            per_requirement=tuple(contributions),
            covered_weight=covered / total_weight if total_weight > 0 else 0.0,
            missing_keys=tuple(missing),
        )
