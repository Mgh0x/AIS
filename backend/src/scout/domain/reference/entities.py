"""Football reference-data entities (BC-2, FAZ 017).

The static, shared football universe the platform reasons against:
federations, countries, competitions (extended), seasons, stages, venues,
positions and provider-id mappings.

Design invariants:
- A **position** is an on-pitch label (GK/CB/RW…); a **role** (domain/roles)
  is a versioned, weighted tactical demand profile. They are different
  concepts by charter glossary; the positions table never replaces roles.
- **Seasons and stages decompose competition structure** (R2026-015):
  competition formats vary per season (split leagues, group phases,
  knockout rounds), so structure lives on the season, never encoded as
  temporary rules on the competition row.
- **Provider IDs** are a generic mapping (entity type + entity + provider
  + provider key) so external identifiers (StatsBomb competition_id,
  Opta ids, …) never leak into domain fields; the FAZ 019 licensing ledger
  and FAZ 022 adapters consume this table.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from scout.shared import (
    CompetitionId,
    CountryId,
    FederationId,
    PositionId,
    SeasonId,
    SourceVersion,
    StageId,
    VenueId,
)

_COUNTRY_CODE_RE = re.compile(r"^[A-Z]{3}$")
_POSITION_CODE_RE = re.compile(r"^[A-Z]{2,4}$")
_FEDERATION_CODE_MAX = 8


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"


class FederationKind(StrEnum):
    WORLD = "world"
    CONFEDERATION = "confederation"
    NATIONAL_ASSOCIATION = "national_association"


class StageKind(StrEnum):
    LEAGUE = "league"
    GROUP = "group"
    KNOCKOUT = "knockout"
    PLAYOFF = "playoff"


class PositionLine(StrEnum):
    GOALKEEPER = "goalkeeper"
    DEFENDER = "defender"
    MIDFIELDER = "midfielder"
    FORWARD = "forward"


class PositionSide(StrEnum):
    CENTER = "center"
    LEFT = "left"
    RIGHT = "right"
    NONE = "none"


class ProviderName(StrEnum):
    STATSBOMB = "statsbomb"
    FBREF = "fbref"
    TRANSFERMARKT = "transfermarkt"
    OPTA = "opta"
    SKILLCORNER = "skillcorner"
    WYSCOUT = "wyscout"
    FOOTBALLDATA = "football-data.co.uk"


class ReferenceEntityType(StrEnum):
    COMPETITION = "competition"
    SEASON = "season"
    CLUB = "club"
    PLAYER = "player"
    VENUE = "venue"
    COUNTRY = "country"


@dataclass(frozen=True, slots=True)
class Federation:
    """Governing body: world body (FIFA) → confederations → national associations.

    ``parent_id`` points at the governing body one level up (UEFA → FIFA),
    mirroring the FIFA statutes hierarchy (R2026-015).
    """

    id: FederationId
    code: str
    name: str
    kind: FederationKind
    parent_id: FederationId | None = None
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("federation name is mandatory")
        if not self.code.isupper() or not self.code or len(self.code) > _FEDERATION_CODE_MAX:
            raise ValueError("federation code must be 1-8 uppercase chars")


@dataclass(frozen=True, slots=True)
class Country:
    """A country/territory with its governing national association (if any)."""

    id: CountryId
    code: str  # ISO 3166-1 alpha-3, e.g. ENG, ESP
    name: str
    federation_id: FederationId | None = None
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("country name is mandatory")
        if not _COUNTRY_CODE_RE.match(self.code):
            raise ValueError("country code must be ISO 3166-1 alpha-3 (3 uppercase letters)")


@dataclass(frozen=True, slots=True)
class Season:
    """One edition of a competition (e.g. Premier League 2025/26).

    ``season_year`` is the calendar start year of the season (2025 for
    2025/26), matching the ``season`` integer convention used by
    ``league_strengths`` and ``player_season_metrics``.
    """

    id: SeasonId
    competition_id: CompetitionId
    season_year: int
    name: str
    start_date: date | None = None
    end_date: date | None = None
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("season name is mandatory")
        if self.season_year <= 0:
            raise ValueError("season_year must be a positive int")
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("season start_date must not be after end_date")


@dataclass(frozen=True, slots=True)
class Stage:
    """A phase of a season: league phase, group stage, knockout round…"""

    id: StageId
    season_id: SeasonId
    name: str
    kind: StageKind
    stage_order: int
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("stage name is mandatory")
        if self.stage_order < 0:
            raise ValueError("stage_order must be >= 0")


@dataclass(frozen=True, slots=True)
class Venue:
    """A stadium/ground; ``is_neutral`` marks neutral-venue competitions."""

    id: VenueId
    name: str
    city: str | None = None
    country_id: CountryId | None = None
    capacity: int | None = None
    is_neutral: bool = False
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("venue name is mandatory")
        if self.capacity is not None and self.capacity <= 0:
            raise ValueError("venue capacity must be positive")


@dataclass(frozen=True, slots=True)
class Position:
    """A canonical on-pitch position label (the taxonomy, not a role)."""

    id: PositionId
    code: str
    name: str
    line: PositionLine
    side: PositionSide
    description: str | None = None
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("position name is mandatory")
        if not _POSITION_CODE_RE.match(self.code):
            raise ValueError("position code must be 2-4 uppercase letters")


@dataclass(frozen=True, slots=True)
class ProviderId:
    """Mapping of a reference entity to a provider's stable identifier.

    The pair (provider, entity_type, provider_key) is unique — a provider
    key resolves to exactly one entity of a type; an entity has at most one
    key per provider per type.
    """

    entity_type: ReferenceEntityType
    entity_id: uuid.UUID
    provider: ProviderName
    provider_key: str
    source: SourceVersion = field(default_factory=lambda: SourceVersion(source="seed", version="1"))

    def __post_init__(self) -> None:
        if not self.provider_key:
            raise ValueError("provider_key is mandatory")
