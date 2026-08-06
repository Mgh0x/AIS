"""Club and Player entities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from scout.shared import (
    ClubId,
    CompetitionId,
    CountryId,
    PlayerId,
    SourceVersion,
    StrEnum_,
    VenueId,
)


class PlayerStatus(StrEnum_):
    ACTIVE = "active"
    INJURED = "injured"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class Player:
    id: PlayerId
    full_name: str
    birth_date: date
    nationality: str
    preferred_foot: str
    position: str
    market_value_minor: int | None = None
    contract_until: date | None = None
    status: PlayerStatus = PlayerStatus.ACTIVE
    duplicate_of: PlayerId | None = None
    source: SourceVersion = field(
        default_factory=lambda: SourceVersion(source="system", version="1")
    )

    def __post_init__(self) -> None:
        if not self.full_name:
            raise ValueError("player name is mandatory")


@dataclass(frozen=True, slots=True)
class Club:
    id: ClubId
    name: str
    short_code: str
    country: str
    competition_id: CompetitionId | None
    tactical_system: str = "4-2-3-1"
    budget_minor: int | None = None
    venue_id: VenueId | None = None
    country_id: CountryId | None = None
    founded_year: int | None = None
    is_national: bool = False
    source: SourceVersion = field(
        default_factory=lambda: SourceVersion(source="system", version="1")
    )

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("club name is mandatory")
        if self.founded_year is not None and self.founded_year < 0:
            raise ValueError("founded_year must be a positive int")
