"""Role definitions — the demand model.

A role is NOT a position. It is the tactical profile a club needs filled:
a named set of weighted metric requirements. The decision engine evaluates
a player *against a role*, never in a vacuum.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from scout.shared import RoleId


class RoleCategory(StrEnum):
    GOALKEEPER = "goalkeeper"
    DEFENDER = "defender"
    MIDFIELDER = "midfielder"
    FORWARD = "forward"


class RequirementDirection(StrEnum):
    HIGHER_IS_BETTER = "higher_is_better"
    LOWER_IS_BETTER = "lower_is_better"


@dataclass(frozen=True, slots=True)
class RoleRequirement:
    metric_key: str
    weight: float  # role-specific importance, normalized
    direction: RequirementDirection
    target: float  # the value signifying a good fit for the role
    semantics: str  # human-readable meaning (explainability contract)

    def __post_init__(self) -> None:
        if not 0.0 <= self.weight <= 1.0:
            raise ValueError("requirement weight out of [0,1]")
        if not self.metric_key:
            raise ValueError("metric_key is mandatory")
        if not self.semantics:
            raise ValueError("semantics is mandatory")


@dataclass(slots=True)
class Role:
    id: RoleId
    name: str
    category: RoleCategory
    formation_context: str
    description: str
    requirements: list[RoleRequirement] = field(default_factory=list)
    version: str = "1"

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("role name is mandatory")
        self._normalize_weights()

    def _normalize_weights(self) -> None:
        total = sum(r.weight for r in self.requirements)
        if total <= 0.0:
            return
        self.requirements = [
            RoleRequirement(
                metric_key=r.metric_key,
                weight=r.weight / total,
                direction=r.direction,
                target=r.target,
                semantics=r.semantics,
            )
            for r in self.requirements
        ]

    @property
    def requirement_keys(self) -> set[str]:
        return {r.metric_key for r in self.requirements}
