"""Decision entities — the answer, as an auditable record.

The Decision is the platform's output contract. It must never hide
uncertainty: every field in ``DecisionScoreResult`` ships unconditionally.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from scout.domain.metrics.envelope import DEFAULT_GAME_STATE_WEIGHTS
from scout.shared import (
    ClubId,
    DecisionId,
    PlayerId,
    RoleId,
    StrEnum_,
    TenantId,
)


class Verdict(StrEnum):
    RECOMMENDED = "RECOMMENDED"
    MONITOR = "MONITOR"  # insufficient conviction; track and re-evaluate
    AVOID = "AVOID"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class DecisionStatus(StrEnum_):
    DRAFT = "draft"
    FINAL = "final"
    SUPERSEDED = "superseded"


@dataclass(frozen=True, slots=True)
class DecisionContext:
    """Financial and sporting constraints supplied for one decision."""

    transfer_fee_minor: int | None = None
    wage_weekly_minor: int | None = None
    budget_limit_minor: int | None = None
    constraint_version: str = "1"

    def __post_init__(self) -> None:
        for label, value in (
            ("transfer_fee_minor", self.transfer_fee_minor),
            ("wage_weekly_minor", self.wage_weekly_minor),
            ("budget_limit_minor", self.budget_limit_minor),
        ):
            if value is not None and value < 0:
                raise ValueError(f"{label} must be non-negative")
        if (
            self.transfer_fee_minor is not None
            and self.budget_limit_minor is not None
            and self.transfer_fee_minor > self.budget_limit_minor
        ):
            raise ValueError("transfer fee exceeds the decision budget")
        if not self.constraint_version:
            raise ValueError("constraint_version is mandatory")


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """One grounded reason behind the decision, mapped to a verified metric."""

    metric_key: str
    value: float
    per90: float
    percentile: float
    game_state: str
    opponent_quality_index: float
    league_strength_index: float
    reliability: float
    feature_importance: float
    explanation: str
    source: str
    version: str
    data_quality: str = "D"


@dataclass(frozen=True, slots=True)
class DecisionScoreResult:
    """The complete, audit-ready answer. No field is conditional."""

    verdict: Verdict
    score: float  # 0..1 overall fit
    probability: float  # model's calibrated P(success)
    confidence: float  # 0..1
    ci_low: float
    ci_high: float
    rules_component: float
    model_component: float
    model_version: str
    training_version: str
    data_quality: str
    evidence: tuple[EvidenceItem, ...] = ()
    rationale: str | None = None
    model_registry_id: uuid.UUID | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.score <= 1.0:
            raise ValueError("score out of [0,1]")
        if not 0.0 <= self.probability <= 1.0:
            raise ValueError("probability out of [0,1]")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence out of [0,1]")
        if not self.ci_low <= self.probability <= self.ci_high:
            raise ValueError("CI invariant violated")
        for label, value in (
            ("rules_component", self.rules_component),
            ("model_component", self.model_component),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{label} out of [0,1]")
        if self.data_quality not in {"A", "B", "C", "D"}:
            raise ValueError("unknown data quality grade")
        both_empty = not self.rules_component and not self.model_component
        if both_empty and self.verdict != Verdict.INSUFFICIENT_DATA:
            raise ValueError("both components empty outside INSUFFICIENT_DATA")


@dataclass(slots=True)
class Decision:
    id: DecisionId
    club_id: ClubId
    player_id: PlayerId
    role_id: RoleId
    result: DecisionScoreResult
    context: DecisionContext = field(default_factory=DecisionContext)
    idempotency_key: str | None = None
    tenant_id: TenantId | None = None
    status: DecisionStatus = DecisionStatus.FINAL
    created_by: str = "system"
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    source: str = "decision-engine"
    version: str = "1"

    def supersede(self) -> None:
        if self.status is DecisionStatus.FINAL:
            self.status = DecisionStatus.SUPERSEDED


@dataclass(frozen=True, slots=True)
class DecisionOptions:
    explain_llm: bool = False
    model_version: str | None = None
    metric_version: str = "1"
    game_state_weights: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_GAME_STATE_WEIGHTS)
    )


@dataclass(frozen=True, slots=True)
class DecisionInput:
    """Everything the pipeline needs to build a decision.

    Brought from repositories by the service; pure data, no I/O here.
    """

    club_id: ClubId
    player_id: PlayerId
    role_id: RoleId
    season: int
    player: object
    club: object
    role: object
    metrics: object  # MetricBundle
    options: DecisionOptions = DecisionOptions()


@dataclass(frozen=True, slots=True)
class ComponentResult:
    rules_component: float
    model_component: float
    probability: float
    model_ci: tuple[float, float]  # (low, high)
    feature_importance: dict[str, float]
    model_version: str
    training_version: str
    registry_id: uuid.UUID | None = None
