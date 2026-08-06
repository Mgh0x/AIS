"""The Contextual Metric envelope.

Football rule: **never evaluate players using averages.** Every metric value
must carry the context in which it was produced, plus its reliability,
confidence and provenance. This module defines that envelope and the
functions that compute reliability and percentiles.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from scout.shared import SourceVersion, StrEnum_

MINUTES_PER_GAME = 90
MEDIAN_QUANTILE = 0.5
DATA_QUALITY_CONFIDENCE_CAP: dict[str, float] = {
    "A": 0.95,
    "B": 0.85,
    "C": 0.70,
    "D": 0.55,
}


class GameState(StrEnum_):
    """Canonical game-state buckets for contextualization.

    Buckets are fixed and enumerable so baselines stay comparable across
    seasons and providers. Additional granularity is a schema decision,
    never an ad-hoc string.
    """

    OPEN_DRAW = "open_draw"
    OPEN_LEAD = "open_lead"
    OPEN_TRAIL = "open_trail"
    SET_PIECE = "set_piece"
    TRANSITION = "transition"


class DataQualityGrade(StrEnum):
    """Provenance-based grade of the underlying source.

    A → provider-grade, verified coordinates/events, full coverage
    B → provider-grade, partial coverage (some matches missing)
    C → aggregated or reconstructed data (quality mapping errors possible)
    D → manual/estimated inputs; use only as supporting evidence
    """

    A = "A"
    B = "B"
    C = "C"
    D = "D"

    @property
    def cap_confidence(self) -> float:
        """Maximum confidence contribution this grade may grant."""
        return DATA_QUALITY_CONFIDENCE_CAP[self.value]


DEFAULT_GAME_STATE_WEIGHTS: dict[str, float] = {
    "open_draw": 1.0,
    "open_lead": 1.0,
    "open_trail": 1.0,
    "set_piece": 0.5,
    "transition": 1.0,
}


def reliability_from_minutes(
    minutes: int,
    minimum_games_underpinning: int,
    minutes_per_game: int = MINUTES_PER_GAME,
) -> float:
    """Reliability in [0,1] from minutes coverage.

    Linear-in-games saturating reliability: a player with fewer
    ``minimum_games_underpinning`` full games is downweighted; the knife is
    explicit and explainable (the MGU threshold lives in config).
    """
    if minutes <= 0:
        return 0.0
    games_equivalent = minutes / minutes_per_game
    if minimum_games_underpinning <= 0:
        return 1.0
    return min(1.0, games_equivalent / minimum_games_underpinning)


def confidence_interval(
    mean: float,
    reliability: float,
    dispersion: float,
    confidence_cap: float,
) -> tuple[float, float]:
    """A confidence interval that widens as reliability drops.

    The half-width grows with ``1 - reliability`` so that thin or poor-
    quality baselines produce a *wider* bracket — we never pretend thin
    data is precise. ``ci_low <= mean <= ci_high`` is a domain invariant.
    """
    if confidence_cap < 0.0 or confidence_cap > 1.0:
        raise ValueError("confidence_cap must be in [0, 1]")
    half_width = dispersion * (1.0 + (1.0 - min(1.0, max(0.0, reliability))))
    low = max(-math.inf, mean - half_width)
    high = min(math.inf, mean + half_width)
    if high < low:
        high = low
    return low, high


@dataclass(frozen=True, slots=True)
class Percentage:
    """Normalized probability/strength value with range invariant."""

    value: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"percentage out of range: {self.value}")

    def __float__(self) -> float:
        return self.value


@dataclass(frozen=True, slots=True)
class ContextualMetric:
    """One metric value in its full context.

    No field optional: context is mandatory by construction.
    """

    metric_key: str
    value: float  # raw accumulated value (e.g. total progressive carries)
    per90: float  # rate normalized to 90 minutes
    minutes: int
    samples: int
    game_state: GameState
    opponent_quality_index: float  # 0..1, 1 = strongest opposition faced
    league_strength_index: float  # 0..1, 1 = strongest league
    reliability: float  # 0..1, from minutes/samples coverage
    confidence: float  # 0..1
    ci_low: float
    ci_high: float
    data_quality: DataQualityGrade
    source: SourceVersion

    def __post_init__(self) -> None:
        if self.opponent_quality_index < 0.0 or self.opponent_quality_index > 1.0:
            raise ValueError("opponent_quality_index out of [0,1]")
        if self.league_strength_index < 0.0 or self.league_strength_index > 1.0:
            raise ValueError("league_strength_index out of [0,1]")
        if not 0.0 <= self.reliability <= 1.0:
            raise ValueError("reliability out of [0,1]")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence out of [0,1]")
        if not self.ci_low <= self.per90 <= self.ci_high:
            raise ValueError("CI invariant violated: ci_low <= per90 <= ci_high")

    def percentile(self, anchors: PercentileAnchors) -> float:
        """Percentile of ``per90`` against versioned anchors.

        Anchors come from the metric definition's stored norm distribution;
        interpolation is linear between anchor quantiles. ``confidence`` in the
        returned percentile mirrors the metric's own confidence.
        """
        return anchors.percentile_of(self.per90)


@dataclass(frozen=True, slots=True)
class PercentileAnchors:
    """Versioned norm distribution for one metric_key.

    ``points`` maps quantiles → values (e.g. {0.5: 1.2, 0.9: 3.1}).
    Quantiles must include 0.5. Extrapolation clamps to [0, 1].
    """

    metric_key: str
    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        if not self.points:
            raise ValueError("anchors must not be empty")
        quantiles = [q for q, _ in self.points]
        if MEDIAN_QUANTILE not in quantiles:
            raise ValueError("anchors must include the 0.5 quantile")
        if sorted(quantiles) != quantiles:
            raise ValueError("anchor quantiles must be ascending")
        vals = [v for _, v in self.points]
        if sorted(vals) != vals:
            raise ValueError("anchor values must be ascending with quantiles")

    def percentile_of(self, value: float) -> float:
        quantiles = [q for q, _ in self.points]
        values = [v for _, v in self.points]
        if value <= values[0]:
            return max(0.0, quantiles[0])
        if value >= values[-1]:
            return min(1.0, quantiles[-1])
        for i in range(len(values) - 1):
            v0, v1 = values[i], values[i + 1]
            if v0 <= value <= v1:
                q0, q1 = quantiles[i], quantiles[i + 1]
                frac = (value - v0) / (v1 - v0) if v1 > v0 else 0.0
                return q0 + frac * (q1 - q0)
        raise AssertionError("unreachable")


class MetricBundle:
    """A player's contextual metrics across game states, for one season.

    Supports coalescing the same metric_key across game-state buckets using
    a state weight, so the decision engine can evaluate a player *for a role*
    rather than in the abstract.
    """

    def __init__(
        self,
        player_id: object,
        season: int,
        metrics: list[ContextualMetric],
        anchors: dict[str, PercentileAnchors],
    ) -> None:
        if season <= 0:
            raise ValueError("season must be a positive int")
        self.player_id = player_id
        self.season = season
        self._metrics = list(metrics)
        self.anchors = dict(anchors)

    @property
    def metrics(self) -> tuple[ContextualMetric, ...]:
        return tuple(self._metrics)

    def for_key(self, metric_key: str) -> list[ContextualMetric]:
        return [m for m in self._metrics if m.metric_key == metric_key]

    def coalesced(self, metric_key: str, weights: dict[GameState, float]) -> ContextualMetric:
        """Merge buckets for a metric into one state-weighted value.

        ``weights`` is the role's game-state emphasis (e.g. a defensive-mid
        role weights OPEN_LEAD and TRANSITION higher). Weights need not sum
        to 1; they are normalized here. Samples-weighted averaging keeps
        confidence honest — high-volume states dominate.
        """
        rows = self.for_key(metric_key)
        if not rows:
            raise KeyError(f"no metrics for {metric_key}")
        wts = [weights.get(r.game_state, 0.0) for r in rows]
        total_w = sum(wts)
        if total_w <= 0.0:
            # No state emphasized: fall back to samples-weighted (already the
            # honest default for confidence — high-volume states dominate).
            wts = [float(r.samples) for r in rows]
            total_w = sum(wts)
        if total_w <= 0.0:
            raise KeyError(f"no usable weighting for {metric_key}")
        per90 = sum(r.per90 * w / total_w for r, w in zip(rows, wts, strict=False))
        samples = sum(r.samples for r in rows)
        minutes = sum(r.minutes for r in rows)
        reliability = sum(r.reliability * w / total_w for r, w in zip(rows, wts, strict=False))
        # Composite CI width — simple worst-case-aggregate (documented).
        lo = min(r.ci_low for r in rows)
        hi = max(r.ci_high for r in rows)
        # Strictest (worst) data-quality grade governs the confidence cap,
        # and its provenance governs the merged row.
        strictest = min(rows, key=lambda g: g.data_quality.cap_confidence)
        quality = strictest.data_quality
        confidence = min(
            sum(r.confidence * w / total_w for r, w in zip(rows, wts, strict=False)),
            quality.cap_confidence,
        )
        return ContextualMetric(
            metric_key=metric_key,
            value=sum(r.value * w / total_w for r, w in zip(rows, wts, strict=False)),
            per90=per90,
            minutes=minutes,
            samples=samples,
            game_state=GameState.OPEN_DRAW,
            opponent_quality_index=sum(
                r.opponent_quality_index * w / total_w for r, w in zip(rows, wts, strict=False)
            ),
            league_strength_index=sum(
                r.league_strength_index * w / total_w for r, w in zip(rows, wts, strict=False)
            ),
            reliability=reliability,
            confidence=confidence,
            ci_low=lo,
            ci_high=hi,
            data_quality=quality,
            source=strictest.source,
        )
