"""Competition and league-strength entities — the league context layer."""

from __future__ import annotations

from dataclasses import dataclass, field

from scout.domain.reference.entities import Gender
from scout.shared import CompetitionId, FederationId, SourceVersion


@dataclass(frozen=True, slots=True)
class Competition:
    id: CompetitionId
    name: str
    country: str
    tier: int
    domain: str  # e.g. "club" | "international"
    federation_id: FederationId | None = None
    gender: Gender = Gender.MALE
    source: SourceVersion = field(
        default_factory=lambda: SourceVersion(source="system", version="1")
    )


@dataclass(frozen=True, slots=True)
class LeagueStrength:
    """Time-banded, versioned strength index for a competition-season.

    ``index`` ∈ [0,1] where 1 = strongest. Re-baselining bumps ``version``;
    it never silently rewrites history.
    """

    competition_id: CompetitionId
    season: int
    index: float
    methodology: str
    source: SourceVersion = field(
        default_factory=lambda: SourceVersion(source="model:elo", version="1")
    )

    def __post_init__(self) -> None:
        if not 0.0 <= self.index <= 1.0:
            raise ValueError("league strength index out of [0,1]")
        if self.season <= 0:
            raise ValueError("season must be a positive int")
        if not self.methodology:
            raise ValueError("methodology is mandatory (explainability)")
