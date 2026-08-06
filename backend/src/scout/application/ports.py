"""Repository ports (Protocols).

The decision engine depends on these interfaces, never on SQLAlchemy.
Implementations live in ``scout/infrastructure/db``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

from scout.domain.clubs.entities import Club, Player, PlayerStatus
from scout.domain.competitions.entities import Competition, LeagueStrength
from scout.domain.decisions.entities import Decision
from scout.domain.metrics.envelope import MetricBundle
from scout.domain.players.entities import (
    FieldConfidence,
    IdentityResolution,
    PlayerAlias,
    PlayerMembership,
    ProviderIdentityMapping,
)
from scout.domain.reference.entities import (
    Country,
    Federation,
    Position,
    ProviderName,
    ReferenceEntityType,
    Season,
    Stage,
    Venue,
)
from scout.domain.roles.entities import Role
from scout.shared import (
    ClubId,
    CompetitionId,
    CountryId,
    DecisionId,
    FederationId,
    PlayerId,
    PositionId,
    RoleId,
    SeasonId,
    StrEnum_,
    TenantId,
)


class VerdictFilter(StrEnum_):
    pass


@dataclass(frozen=True, slots=True)
class Paged[T]:
    items: list[T]
    total: int
    page: int
    page_size: int


class PlayerRepository(Protocol):
    async def get(self, player_id: PlayerId) -> Player | None: ...

    async def list(
        self,
        *,
        q: str | None = None,
        competition_id: CompetitionId | None = None,
        position: str | None = None,
        status: PlayerStatus | None = None,
        limit: int,
        offset: int,
    ) -> Paged[Player]: ...


class ClubRepository(Protocol):
    async def get(self, club_id: ClubId) -> Club | None: ...


class CompetitionRepository(Protocol):
    async def get(self, competition_id: CompetitionId) -> Competition | None: ...


class ReferenceDataRepository(Protocol):
    """FAZ 017 read model over the football reference universe.

    Query-only by design: the seeded reference universe is immutable in this
    phase; writes land via the ingestion pipeline (FAZ 021+) guarded by the
    FAZ 019 provenance gate.
    """

    async def get_federation(self, federation_id: FederationId) -> Federation | None: ...

    async def list_federations(self) -> list[Federation]: ...

    async def get_country(self, country_id: CountryId) -> Country | None: ...

    async def list_countries(self) -> list[Country]: ...

    async def list_positions(self) -> list[Position]: ...

    async def get_position(self, position_id: PositionId) -> Position | None: ...

    async def list_venues(self) -> list[Venue]: ...

    async def list_seasons(self, competition_id: CompetitionId | None = None) -> list[Season]: ...

    async def list_stages(self, season_id: SeasonId) -> list[Stage]: ...

    async def get_provider_key(
        self,
        entity_type: ReferenceEntityType,
        entity_id: object,
        provider: ProviderName,
    ) -> str | None: ...

    async def resolve_entity_by_provider_key(
        self,
        provider: ProviderName,
        entity_type: ReferenceEntityType,
        provider_key: str,
    ) -> object | None: ...


class LeagueStrengthRepository(Protocol):
    async def get(self, competition_id: CompetitionId, season: int) -> LeagueStrength | None: ...


class RoleRepository(Protocol):
    async def get(self, role_id: RoleId) -> Role | None: ...

    async def list(self) -> list[Role]: ...


class MetricRepository(Protocol):
    async def load_bundle(
        self,
        player_id: PlayerId,
        season: int,
        competition_id: CompetitionId | None = None,
        metric_version: str = "1",
    ) -> MetricBundle: ...


class ModelRegistryRepository(Protocol):
    async def get_active(
        self, model_name: str, model_version: str | None = None
    ) -> ModelRecord | None: ...


@dataclass(frozen=True, slots=True)
class ModelRecord:
    """Pinned, deployable model artifact metadata."""

    model_name: str
    model_version: str
    training_version: str
    status: str  # "active" | "candidate" | "retired"
    params: dict[str, object]  # versioned hyperparameters/coefficients
    metrics_snapshot: dict[str, float]
    artifact_uri: str
    registry_id: uuid.UUID | None = None


class DecisionRepository(Protocol):
    async def save(self, decision: Decision) -> None: ...

    async def get_by_idempotency_key(self, key: str, *, tenant_id: TenantId) -> Decision | None: ...

    async def get(self, decision_id: DecisionId, *, tenant_id: TenantId) -> Decision | None: ...

    async def list(
        self,
        *,
        tenant_id: TenantId,
        club_id: ClubId | None = None,
        player_id: PlayerId | None = None,
        role_id: RoleId | None = None,
        model_version: str | None = None,
        verdict: str | None = None,
        limit: int,
        offset: int,
    ) -> Paged[Decision]: ...


@dataclass(frozen=True, slots=True)
class IdentityProfile:
    """A player's full identity picture — read model, not persisted."""

    player_id: PlayerId
    aliases: list[PlayerAlias]
    provider_mappings: list[ProviderIdentityMapping]
    memberships: list[PlayerMembership]
    field_confidences: list[FieldConfidence]


class IdentityRepository(Protocol):
    """FAZ 018 identity data access — player attachments and resolution log."""

    async def add_alias(self, alias: PlayerAlias) -> None: ...

    async def list_aliases(self, player_id: PlayerId) -> list[PlayerAlias]: ...

    async def add_provider_mapping(self, mapping: ProviderIdentityMapping) -> None: ...

    async def list_provider_mappings(
        self, player_id: PlayerId
    ) -> list[ProviderIdentityMapping]: ...

    async def find_conflicting_provider(
        self, provider_key: str, external_id: str
    ) -> PlayerId | None: ...

    async def add_membership(self, membership: PlayerMembership) -> None: ...

    async def list_memberships(self, player_id: PlayerId) -> list[PlayerMembership]: ...

    async def list_all_memberships(self) -> list[PlayerMembership]: ...

    async def list_all_provider_mappings(
        self,
    ) -> list[ProviderIdentityMapping]: ...

    async def set_field_confidence(self, record: FieldConfidence) -> None: ...

    async def list_field_confidences(self, player_id: PlayerId) -> list[FieldConfidence]: ...

    async def record_resolution(self, resolution: IdentityResolution) -> None: ...

    async def list_resolutions(
        self,
        primary: PlayerId | None = None,
        secondary: PlayerId | None = None,
    ) -> list[IdentityResolution]: ...

    async def repoint_children(self, from_id: PlayerId, to_id: PlayerId) -> None: ...

    async def set_duplicate_of(self, player_id: PlayerId, canonical: PlayerId | None) -> None: ...
