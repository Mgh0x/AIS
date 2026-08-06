"""ML ports (Protocols) + the hybrid pipeline.

Rules: LLMs never compute; models must report uncertainty; nothing is optional.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

from scout.domain.decisions.entities import Decision, EvidenceItem
from scout.domain.metrics.envelope import DEFAULT_GAME_STATE_WEIGHTS, GameState, MetricBundle
from scout.domain.roles.entities import Role


@dataclass(frozen=True, slots=True)
class FeatureVector:
    """Standardized, verified features for the model.

    Built strictly from contextual metrics — the model never sees raw or
    unverified inputs.
    """

    features: dict[str, float]
    avg_reliability: float
    data_quality_cap: float
    season: int


@dataclass(frozen=True, slots=True)
class ProbabilityPrediction:
    probability: float
    ci_low: float
    ci_high: float
    feature_importance: dict[str, float]
    model_version: str
    training_version: str
    registry_id: uuid.UUID | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.probability <= 1.0:
            raise ValueError("probability out of [0,1]")
        if not self.ci_low <= self.probability <= self.ci_high:
            raise ValueError("CI invariant violated")
        if abs(sum(self.feature_importance.values()) - 1.0) > 1e-3:
            raise ValueError("feature importance must sum to 1")


class ProbabilityModel(Protocol):
    @property
    def model_version(self) -> str: ...

    @property
    def training_version(self) -> str: ...

    def predict(self, features: FeatureVector) -> ProbabilityPrediction: ...


@dataclass(frozen=True, slots=True)
class RequirementScore:
    metric_key: str
    weight: float
    percentile: float  # adjusted (1-x for lower_is_better)
    contribution: float  # percentile * weight
    explanation: str


@dataclass(frozen=True, slots=True)
class RulesCheckResult:
    score: float  # weighted percentile role-fit, in [0,1]
    per_requirement: tuple[RequirementScore, ...]
    covered_weight: float  # fraction of role weight with data present
    missing_keys: tuple[str, ...]


class RulesScorer(Protocol):
    def score(self, role: Role, bundle: MetricBundle) -> RulesCheckResult: ...


class Explainer(Protocol):
    def enabled(self) -> bool: ...

    def explain(self, decision: Decision) -> str | None: ...


@dataclass(frozen=True, slots=True)
class EvidenceContext:
    state_weights: dict[GameState, float]


class CombineConfig:
    """Immutable thresholds for the combine step (config-driven)."""

    def __init__(
        self,
        *,
        agreement_weight: float,
        data_quality_cap_fallback: float,
        recommend_threshold: float,
        avoid_threshold: float,
        require_minimum_games: bool = True,
    ) -> None:
        self.agreement_weight = agreement_weight
        self.data_quality_cap_fallback = data_quality_cap_fallback
        self.recommend_threshold = recommend_threshold
        self.avoid_threshold = avoid_threshold
        self.require_minimum_games = require_minimum_games


def build_evidence(
    rules: RulesCheckResult,
    metrics: MetricBundle,
    state_weights: dict[GameState, float] | None = None,
    feature_importance: dict[str, float] | None = None,
) -> list[EvidenceItem]:
    """Assemble grounded evidence items from per-requirement scores."""
    items: list[EvidenceItem] = []
    anchors = metrics.anchors
    for req in rules.per_requirement:
        rows = metrics.for_key(req.metric_key)
        if not rows:
            continue
        weights = state_weights or {
            GameState(key): value for key, value in DEFAULT_GAME_STATE_WEIGHTS.items()
        }
        representative = metrics.coalesced(req.metric_key, weights)
        anchors_for = anchors.get(req.metric_key)
        percentile = (
            anchors_for.percentile_of(representative.per90) if anchors_for else req.percentile
        )
        items.append(
            EvidenceItem(
                metric_key=req.metric_key,
                value=representative.value,
                per90=representative.per90,
                percentile=percentile,
                game_state=representative.game_state.value,
                opponent_quality_index=representative.opponent_quality_index,
                league_strength_index=representative.league_strength_index,
                reliability=representative.reliability,
                feature_importance=(
                    feature_importance.get(req.metric_key, req.contribution)
                    if feature_importance is not None
                    else req.contribution
                ),
                explanation=req.explanation,
                source=representative.source.source,
                version=representative.source.version,
                data_quality=representative.data_quality.value,
            )
        )
    return items
