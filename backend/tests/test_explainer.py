"""GuardedEvidenceExplainer tests."""

from __future__ import annotations

from scout.domain.decisions.entities import (
    Decision,
    DecisionScoreResult,
    EvidenceItem,
    Verdict,
)
from scout.infrastructure.llm.explainer import GuardedEvidenceExplainer


def test_disabled_explainer_returns_none() -> None:
    explainer = GuardedEvidenceExplainer(enabled=False)
    assert explainer.enabled() is False


def test_enabled_explainer_with_no_evidence() -> None:
    from uuid import uuid4

    from scout.shared import DecisionId

    decision = Decision(
        id=DecisionId(uuid4()),
        club_id=uuid4(),
        player_id=uuid4(),
        role_id=uuid4(),
        result=DecisionScoreResult(
            verdict=Verdict.INSUFFICIENT_DATA,
            score=0.0,
            probability=0.0,
            confidence=0.0,
            ci_low=0.0,
            ci_high=1.0,
            rules_component=0.0,
            model_component=0.0,
            model_version="n/a",
            training_version="n/a",
            data_quality="D",
        ),
    )
    explainer = GuardedEvidenceExplainer(enabled=True)
    assert explainer.explain(decision) is not None


def test_enabled_explainer_formats_evidence() -> None:
    from uuid import uuid4

    from scout.shared import DecisionId

    result = DecisionScoreResult(
        verdict=Verdict.RECOMMENDED,
        score=0.75,
        probability=0.82,
        confidence=0.70,
        ci_low=0.65,
        ci_high=0.90,
        rules_component=0.70,
        model_component=0.80,
        model_version="calibrated-glm-v1",
        training_version="features-2026-01",
        data_quality="A",
        evidence=(
            EvidenceItem(
                metric_key="expected_threat_p90",
                value=1.35,
                per90=1.35,
                percentile=0.75,
                game_state="open_draw",
                opponent_quality_index=0.72,
                league_strength_index=0.85,
                reliability=0.9,
                feature_importance=0.4,
                explanation="High expected threat.",
                source="provider-a",
                version="v1",
                data_quality="A",
            ),
        ),
    )
    decision = Decision(
        id=DecisionId(uuid4()),
        club_id=uuid4(),
        player_id=uuid4(),
        role_id=uuid4(),
        result=result,
    )
    explainer = GuardedEvidenceExplainer(enabled=True)
    text = explainer.explain(decision)
    assert text is not None
    assert "RECOMMENDED" in text
    assert "expected_threat_p90" in text
