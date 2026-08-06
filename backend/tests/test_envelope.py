"""Domain invariants for the contextual metric envelope."""

from __future__ import annotations

import pytest

from scout.domain.metrics.envelope import (
    MINUTES_PER_GAME,
    DataQualityGrade,
    GameState,
    MetricBundle,
    PercentileAnchors,
    reliability_from_minutes,
)
from scout.shared import SourceVersion

ANCHORS = PercentileAnchors(
    metric_key="progressive_carries",
    points=((0.0, 0.0), (0.25, 5.0), (0.5, 10.0), (0.75, 15.0), (1.0, 20.0)),
)


def test_reliability_zero_minutes_is_zero() -> None:
    assert reliability_from_minutes(0, minimum_games_underpinning=5) == 0.0


def test_reliability_saturates_at_mgu() -> None:
    assert reliability_from_minutes(5 * MINUTES_PER_GAME, minimum_games_underpinning=5) == 1.0


def test_reliability_is_linear_below_mgu() -> None:
    rel = reliability_from_minutes(2 * MINUTES_PER_GAME, minimum_games_underpinning=4)
    assert rel == pytest.approx(0.5)


def test_reliability_disabled_when_mgu_zero() -> None:
    assert reliability_from_minutes(1, minimum_games_underpinning=0) == 1.0


def test_metric_rejects_broken_ci(metric_factory) -> None:
    with pytest.raises(ValueError):
        metric_factory(ci_low=9.0, ci_high=12.0, per90=8.0)


@pytest.mark.parametrize("grade,expected", [(DataQualityGrade.A, 0.95), (DataQualityGrade.D, 0.55)])
def test_grade_confidence_caps(grade, expected) -> None:
    assert grade.cap_confidence == pytest.approx(expected)


def test_percentile_interpolates(metric_factory) -> None:
    m = metric_factory(per90=15.0)
    assert m.percentile(ANCHORS) == pytest.approx(0.75)


def test_percentile_clamps_below_and_above(metric_factory) -> None:
    assert metric_factory(per90=-5.0).percentile(ANCHORS) == 0.0
    assert metric_factory(per90=999.0).percentile(ANCHORS) == 1.0


def test_anchors_require_median() -> None:
    with pytest.raises(ValueError):
        PercentileAnchors(metric_key="x", points=((0.0, 0.0), (1.0, 10.0)))


def test_coalesced_uses_strictest_provenance(metric_factory) -> None:
    best = metric_factory(
        metric_key="progressive_carries",
        per90=12.0,
        ci_low=10.0,
        ci_high=14.0,
        data_quality=DataQualityGrade.A,
        source=SourceVersion(source="provider-a", version="v1"),
        samples=50,
    )
    worst = metric_factory(
        metric_key="progressive_carries",
        per90=4.0,
        ci_low=2.0,
        ci_high=6.0,
        data_quality=DataQualityGrade.C,
        source=SourceVersion(source="provider-b", version="v2"),
        samples=5,
    )
    bundle = MetricBundle(player_id=None, season=2025, metrics=[best, worst], anchors={})
    merged = bundle.coalesced("progressive_carries", {GameState.OPEN_DRAW: 1.0})
    assert merged.data_quality is DataQualityGrade.C
    assert merged.source.source == "provider-b"


def test_coalesced_missing_key_raises(metric_factory) -> None:
    bundle = MetricBundle(player_id=None, season=2025, metrics=[metric_factory()], anchors={})
    with pytest.raises(KeyError):
        bundle.coalesced("nope", {GameState.OPEN_DRAW: 1.0})


def test_coalesced_falls_back_to_samples_when_weights_zero(metric_factory) -> None:
    high = metric_factory(per90=10.0, ci_low=8.0, ci_high=12.0, samples=90)
    low = metric_factory(per90=2.0, ci_low=0.0, ci_high=4.0, samples=10)
    bundle = MetricBundle(player_id=None, season=2025, metrics=[high, low], anchors={})
    merged = bundle.coalesced("progressive_carries", {GameState.OPEN_DRAW: 0.0})
    assert merged.per90 == pytest.approx(0.9 * 10.0 + 0.1 * 2.0)
