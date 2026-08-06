"""Canonical metric definitions + norm anchors.

Enforces the "never invent football metrics" rule: the decision pipeline can
only reference metrics that are registered here with a definition, units, a
version, and versioned norm anchors (percentile interpolation points).

The keys below are tracking- and event-derived, provider-agnostic. Norm
anchors are illustrative seed values (league-average distributions) that a
re-baseline job replaces from real data — replacing them bumps ``version``.
"""

from __future__ import annotations

from dataclasses import dataclass

from scout.domain.metrics.envelope import PercentileAnchors
from scout.shared import MetricKey


@dataclass(frozen=True, slots=True)
class MetricDefinition:
    metric_key: str
    family: str  # spatial | physical | passing | finishing | duels | pressing
    units: str
    aggregation: str  # how the raw value aggregates (sum | mean | rate)
    description: str
    version: str
    higher_is_better: bool = True
    anchors: PercentileAnchors | None = None

    def __post_init__(self) -> None:
        MetricKey.register(self.metric_key)


def register_defaults() -> dict[str, MetricDefinition]:
    """Seed the canonical registry. Calling twice is idempotent safe."""
    registry: dict[str, MetricDefinition] = {}

    def add(md: MetricDefinition) -> None:
        if md.metric_key in registry:
            raise ValueError(f"duplicate definition for {md.metric_key}")
        registry[md.metric_key] = md

    add(
        MetricDefinition(
            metric_key="progressive_carries_p90",
            family="spatial",
            units="carries",
            aggregation="rate",
            description="Carries that advance the ball a significant distance toward goal, per 90.",
            version="1",
            anchors=PercentileAnchors(
                "progressive_carries_p90",
                ((0.05, 0.2), (0.25, 1.0), (0.5, 2.0), (0.75, 3.4), (0.95, 5.5)),
            ),
        )
    )
    add(
        MetricDefinition(
            metric_key="final_third_entries_p90",
            family="spatial",
            units="entries",
            aggregation="rate",
            description="Ball receptions/entries into the final third, per 90.",
            version="1",
            anchors=PercentileAnchors(
                "final_third_entries_p90",
                ((0.05, 1.5), (0.25, 3.0), (0.5, 4.5), (0.75, 6.5), (0.95, 9.0)),
            ),
        )
    )
    add(
        MetricDefinition(
            metric_key="expected_threat_p90",
            family="spatial",
            units="xT",
            aggregation="rate",
            description="Expected threat contributed per possession action, per 90.",
            version="1",
            anchors=PercentileAnchors(
                "expected_threat_p90",
                ((0.05, 0.15), (0.25, 0.4), (0.5, 0.7), (0.75, 1.1), (0.95, 1.8)),
            ),
        )
    )
    add(
        MetricDefinition(
            metric_key="pressing_intensity",
            family="pressing",
            units="pressures / min poss",
            aggregation="rate",
            description="Pressure actions per minute of opponent possession within trigger zones.",
            version="1",
            anchors=PercentileAnchors(
                "pressing_intensity",
                ((0.05, 0.05), (0.25, 0.12), (0.5, 0.2), (0.75, 0.3), (0.95, 0.45)),
            ),
        )
    )
    add(
        MetricDefinition(
            metric_key="high_intensity_sprints_p90",
            family="physical",
            units="sprints",
            aggregation="rate",
            description="High-intensity accelerations/sprints, per 90.",
            version="1",
            anchors=PercentileAnchors(
                "high_intensity_sprints_p90",
                ((0.05, 12), (0.25, 20), (0.5, 28), (0.75, 38), (0.95, 50)),
            ),
        )
    )
    add(
        MetricDefinition(
            metric_key="distance_covered_p90",
            family="physical",
            units="km",
            aggregation="rate",
            description="Total distance covered, per 90.",
            version="1",
            anchors=PercentileAnchors(
                "distance_covered_p90",
                ((0.05, 9.0), (0.25, 9.8), (0.5, 10.6), (0.75, 11.4), (0.95, 12.4)),
            ),
        )
    )
    add(
        MetricDefinition(
            metric_key="aerial_duels_won_p90",
            family="duels",
            units="duels",
            aggregation="rate",
            description="Aerial duels won, per 90.",
            version="1",
            higher_is_better=True,
            anchors=PercentileAnchors(
                "aerial_duels_won_p90",
                ((0.05, 0.5), (0.25, 1.6), (0.5, 2.8), (0.75, 4.2), (0.95, 6.0)),
            ),
        )
    )
    return registry


DEFAULT_METRIC_DEFINITIONS: dict[str, MetricDefinition] = register_defaults()
