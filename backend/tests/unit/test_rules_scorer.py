"""Role-fit rules scorer: weighted percentile math, missing-metric handling."""

from __future__ import annotations

import pytest

from scout.domain.metrics.envelope import (
    MetricBundle,
    PercentileAnchors,
)
from scout.domain.roles.entities import (
    RequirementDirection,
    Role,
    RoleCategory,
    RoleRequirement,
)
from scout.infrastructure.ml.rules_scorer import RoleRulesScorer
from scout.shared import RoleId


def build_role(requirements: list[RoleRequirement]) -> Role:
    return Role(
        id=RoleId(),
        name="Creative ball-carrier",
        category=RoleCategory.MIDFIELDER,
        formation_context="4-3-3",
        description="carries progress against organized defense",
        requirements=requirements,
    )


METRIC = "progressive_carries"
ANCHORS = {
    METRIC: PercentileAnchors(
        metric_key=METRIC,
        points=((0.0, 0.0), (0.5, 10.0), (1.0, 20.0)),
    )
}


def bundle_with(metric_factory, per90: float, key: str = METRIC) -> MetricBundle:
    m = metric_factory(metric_key=key, per90=per90, ci_low=per90 - 1.0, ci_high=per90 + 1.0)
    return MetricBundle(player_id=None, season=2025, metrics=[m], anchors=ANCHORS)


def test_score_is_weighted_percentile(metric_factory) -> None:
    req = RoleRequirement(METRIC, 1.0, RequirementDirection.HIGHER_IS_BETTER, 15.0, "carries")
    role = build_role([req])
    bundle = bundle_with(metric_factory, per90=15.0)
    result = RoleRulesScorer().score(role, bundle)
    assert result.score == pytest.approx(0.75, abs=1e-6)
    assert result.covered_weight == pytest.approx(1.0)


def test_missing_metric_reduces_coverage(metric_factory) -> None:
    carries = RoleRequirement(
        "progressive_carries", 0.5, RequirementDirection.HIGHER_IS_BETTER, 15.0, "carries"
    )
    pressing = RoleRequirement(
        "pressing_intensity", 0.5, RequirementDirection.HIGHER_IS_BETTER, 0.2, "pressure"
    )
    role = build_role([carries, pressing])
    bundle = MetricBundle(
        player_id=None, season=2025, metrics=[metric_factory(metric_key=METRIC)], anchors=ANCHORS
    )
    result = RoleRulesScorer().score(role, bundle)
    assert "pressing_intensity" in result.missing_keys
    assert result.covered_weight == pytest.approx(0.5)


def test_lower_is_better_inverts(metric_factory) -> None:
    req = RoleRequirement(METRIC, 1.0, RequirementDirection.LOWER_IS_BETTER, 5.0, "avoid lots")
    role = build_role([req])
    bundle = bundle_with(metric_factory, per90=15.0)  # high value, bad for lower_is_better
    result = RoleRulesScorer().score(role, bundle)
    assert result.score == pytest.approx(0.25, abs=1e-6)


def test_score_without_anchors_defaults_to_median(metric_factory) -> None:
    m = metric_factory(per90=7.0, ci_low=6.0, ci_high=8.0)
    bundle = MetricBundle(player_id=None, season=2025, metrics=[m], anchors={})
    req = RoleRequirement(METRIC, 1.0, RequirementDirection.HIGHER_IS_BETTER, 9.0, "x")
    role = build_role([req])
    result = RoleRulesScorer().score(role, bundle)
    assert result.score == 0.5
