"""Decision combine step — pure, testable, config-driven.

Turns the rules + model components into the final audit contract, honoring
the invariants: never hide uncertainty (thin baselines widen CI & lower
confidence), never fabricate a verdict on insufficient evidence.
"""

from __future__ import annotations

from scout.application.ml_ports import CombineConfig
from scout.domain.decisions.entities import (
    ComponentResult,
    DecisionScoreResult,
    EvidenceItem,
    Verdict,
)
from scout.domain.metrics.envelope import DataQualityGrade

MINUTES_PER_GAME = 90


def strictest_grade(evidence: list[EvidenceItem]) -> DataQualityGrade:
    """Strictest (worst) grade across evidence — governs confidence caps."""
    if not evidence:
        return DataQualityGrade.D
    return min(
        (DataQualityGrade(item.data_quality) for item in evidence),
        key=lambda g: g.cap_confidence,
    )


def average_reliability(evidence: list[EvidenceItem]) -> float:
    if not evidence:
        return 0.0
    return sum(e.reliability for e in evidence) / len(evidence)


def verdict_from_score(score: float, config: CombineConfig) -> Verdict:
    if score >= config.recommend_threshold:
        return Verdict.RECOMMENDED
    if score <= config.avoid_threshold:
        return Verdict.AVOID
    return Verdict.MONITOR


def combine(
    components: ComponentResult,
    evidence: list[EvidenceItem],
    config: CombineConfig,
    *,
    total_minutes: int,
    minimum_games: int,
) -> DecisionScoreResult:
    """Produce the final decision record.

    1. Hard gate: below minimum-games-underpinning (when required) the record
       is INSUFFICIENT_DATA no matter how good it looks.
    2. Blend rules + model into a final score.
    3. Confidence = agreement-weighted × reliability, capped by grade.
    4. CI widens as reliability drops (never narrows).
    """
    grade = strictest_grade(evidence)

    if config.require_minimum_games and total_minutes < minimum_games * MINUTES_PER_GAME:
        return DecisionScoreResult(
            verdict=Verdict.INSUFFICIENT_DATA,
            score=0.0,
            probability=components.probability,
            confidence=0.0,
            ci_low=0.0,
            ci_high=1.0,
            rules_component=components.rules_component,
            model_component=components.model_component,
            model_version=components.model_version,
            training_version=components.training_version,
            data_quality=grade.value,
            evidence=tuple(evidence),
            rationale="Insufficient minutes to underpin a reliable assessment.",
            model_registry_id=components.registry_id,
        )

    rel = average_reliability(evidence)
    agreement = 1.0 - abs(components.rules_component - components.model_component)
    raw_confidence = config.agreement_weight * agreement + (1.0 - config.agreement_weight)
    confidence = raw_confidence * rel
    grade_cap = grade.cap_confidence
    confidence = min(confidence, grade_cap, config.data_quality_cap_fallback)
    confidence = max(0.0, min(1.0, confidence))

    score = (components.rules_component + components.model_component) / 2.0
    score = max(0.0, min(1.0, score))

    prob = components.probability
    half = (components.model_ci[1] - components.model_ci[0]) / 2.0
    widened_half = half * (1.0 + (1.0 - rel))
    ci_low = max(0.0, prob - widened_half)
    ci_high = min(1.0, prob + widened_half)
    if ci_high < ci_low:
        ci_high = ci_low

    return DecisionScoreResult(
        verdict=verdict_from_score(score, config),
        score=score,
        probability=prob,
        confidence=confidence,
        ci_low=ci_low,
        ci_high=ci_high,
        rules_component=components.rules_component,
        model_component=components.model_component,
        model_version=components.model_version,
        training_version=components.training_version,
        data_quality=grade.value,
        evidence=tuple(evidence),
        model_registry_id=components.registry_id,
    )
