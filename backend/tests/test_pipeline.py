"""Combine step: abstention gate, confidence caps, verdict thresholds."""

from __future__ import annotations

from scout.application.decisions.pipeline import (
    MINUTES_PER_GAME,
    combine,
    strictest_grade,
    verdict_from_score,
)
from scout.application.ml_ports import CombineConfig
from scout.domain.decisions.entities import (
    ComponentResult,
    EvidenceItem,
    Verdict,
)
from scout.domain.metrics.envelope import DataQualityGrade


def build_result(
    *,
    rules: float = 0.7,
    model: float = 0.7,
    prob: float = 0.7,
    ci: tuple[float, float] = (0.6, 0.8),
    minutes: int = 20 * MINUTES_PER_GAME,
    mgu: int = 10,
    require_mgu: bool = True,
    config: CombineConfig | None = None,
) -> EvidenceItem | list:
    cfg = config or CombineConfig(
        agreement_weight=0.5,
        data_quality_cap_fallback=0.9,
        recommend_threshold=0.6,
        avoid_threshold=0.4,
        require_minimum_games=require_mgu,
    )
    components = ComponentResult(
        rules_component=rules,
        model_component=model,
        probability=prob,
        model_ci=ci,
        feature_importance={},
        model_version="m1",
        training_version="t1",
    )
    evidence = [
        EvidenceItem(
            metric_key="progressive_carries",
            value=10.0,
            per90=10.0,
            percentile=0.8,
            game_state="open_draw",
            opponent_quality_index=0.5,
            league_strength_index=0.6,
            reliability=0.8,
            feature_importance=0.5,
            explanation="ok",
            source="provider-a",
            version="v1",
            data_quality="B",
        )
    ]
    return combine(components, evidence, cfg, total_minutes=minutes, minimum_games=mgu)


def test_insufficient_data_gate() -> None:
    result = build_result(minutes=MINUTES_PER_GAME, mgu=10)
    assert result.verdict is Verdict.INSUFFICIENT_DATA
    assert result.confidence == 0.0
    assert result.ci_low == 0.0 and result.ci_high == 1.0


def test_gate_disabled_allow_minutes() -> None:
    result = build_result(minutes=1, mgu=10, require_mgu=False)
    assert result.verdict is not Verdict.INSUFFICIENT_DATA


def test_verdict_thresholds() -> None:
    cfg = CombineConfig(
        agreement_weight=0.5,
        data_quality_cap_fallback=0.9,
        recommend_threshold=0.6,
        avoid_threshold=0.4,
    )
    assert verdict_from_score(0.8, cfg) is Verdict.RECOMMENDED
    assert verdict_from_score(0.3, cfg) is Verdict.AVOID
    assert verdict_from_score(0.5, cfg) is Verdict.MONITOR


def test_confidence_is_capped_and_bounded() -> None:
    result = build_result(rules=1.0, model=1.0, prob=0.99, ci=(0.98, 1.0), mgu=1)
    assert 0.0 <= result.confidence <= 1.0
    assert result.confidence <= DataQualityGrade.B.cap_confidence + 1e-9


def test_low_reliability_widens_ci() -> None:
    low = build_result(mgu=1, minutes=90)
    high = build_result(mgu=1, minutes=90 * 90)
    assert (high.ci_high - high.ci_low) <= (low.ci_high - low.ci_low)


def test_strictest_grade_empty_is_d() -> None:
    assert strictest_grade([]) is DataQualityGrade.D


def test_strictest_grade_picks_worst() -> None:
    items = [
        EvidenceItem(
            metric_key="k",
            value=1.0,
            per90=1.0,
            percentile=0.5,
            game_state="open_draw",
            opponent_quality_index=0.5,
            league_strength_index=0.5,
            reliability=0.7,
            feature_importance=0.5,
            explanation="e",
            source="s",
            version="v",
            data_quality=grade,
        )
        for grade in ("A", "D", "C")
    ]
    assert strictest_grade(items) is DataQualityGrade.D
