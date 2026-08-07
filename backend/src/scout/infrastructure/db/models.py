"""SQLAlchemy ORM models — normalized, versioned, UUID-keyed."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from scout.common.db import ProvenanceMixin, TimestampMixin
from scout.infrastructure.db.session import Base


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class FederationRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "federations"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("federations.id", ondelete="RESTRICT"), nullable=True
    )


class CountryRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "countries"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(3), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    federation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("federations.id", ondelete="RESTRICT"), nullable=True
    )


class CompetitionRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "competitions"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    country: Mapped[str] = mapped_column(String(64), nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False)
    domain: Mapped[str] = mapped_column(String(32), nullable=False)
    federation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("federations.id", ondelete="RESTRICT"), nullable=True
    )
    gender: Mapped[str] = mapped_column(String(8), nullable=False, server_default="male")


class SeasonRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "seasons"
    __table_args__ = (
        UniqueConstraint("competition_id", "season_year", name="uq_season_comp_year"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    competition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("competitions.id", ondelete="RESTRICT"), nullable=False
    )
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StageRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "stages"
    __table_args__ = (UniqueConstraint("season_id", "stage_order", name="uq_stage_season_order"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    season_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    stage_order: Mapped[int] = mapped_column(Integer, nullable=False)


class VenueRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "venues"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    city: Mapped[str | None] = mapped_column(String(64), nullable=True)
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("countries.id", ondelete="RESTRICT"), nullable=True
    )
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_neutral: Mapped[bool] = mapped_column(server_default="false", nullable=False)


class PositionRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "positions"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    line: Mapped[str] = mapped_column(String(32), nullable=False)
    side: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProviderIdRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "provider_ids"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", "provider", name="uq_provider_id_entity"),
        UniqueConstraint("provider", "entity_type", "provider_key", name="uq_provider_id_key"),
        Index("ix_provider_id_lookup", "provider", "entity_type", "provider_key"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_key: Mapped[str] = mapped_column(String(128), nullable=False)


class ClubRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "clubs"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    short_code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    country: Mapped[str] = mapped_column(String(64), nullable=False)
    competition_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("competitions.id", ondelete="RESTRICT"), nullable=True
    )
    tactical_system: Mapped[str] = mapped_column(String(32), nullable=False)
    budget_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    venue_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("venues.id", ondelete="RESTRICT"), nullable=True
    )
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("countries.id", ondelete="RESTRICT"), nullable=True
    )
    founded_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_national: Mapped[bool] = mapped_column(server_default="false", nullable=False)


class PlayerRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "players"
    __table_args__ = (
        CheckConstraint(
            "duplicate_of IS NULL OR duplicate_of <> id",
            name="ck_players_duplicate_of_not_self",
        ),
        Index(
            "ix_players_full_name_trgm",
            "full_name",
            postgresql_using="gin",
            postgresql_ops={"full_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_players_nationality_trgm",
            "nationality",
            postgresql_using="gin",
            postgresql_ops={"nationality": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    birth_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    nationality: Mapped[str] = mapped_column(String(64), nullable=False)
    preferred_foot: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[str] = mapped_column(String(32), nullable=False)
    market_value_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    duplicate_of: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
    )


class PlayerAliasRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 018 — alternate names for a player (nicknames, transliterations)."""

    __tablename__ = "player_aliases"
    __table_args__ = (
        UniqueConstraint("player_id", "kind", "value", name="uq_player_alias"),
        Index("ix_player_alias_normalized", "normalized"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[str] = mapped_column(String(128), nullable=False)
    normalized: Mapped[str] = mapped_column(String(128), nullable=False, default="")


class ProviderPlayerMappingRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 018 — one (provider, external_id) bridge to a canonical player."""

    __tablename__ = "provider_player_mappings"
    __table_args__ = (
        UniqueConstraint("provider_key", "external_id", name="uq_provider_mapping"),
        Index("ix_provider_mapping_player", "player_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    provider_key: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    verified_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PlayerMembershipRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 018 — club career timeline (contract/loan/youth, date ranges)."""

    __tablename__ = "player_memberships"
    __table_args__ = (
        UniqueConstraint("player_id", "club_id", "start_date", name="uq_player_membership"),
        CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="ck_player_membership_dates",
        ),
        Index("ix_membership_player", "player_id"),
        Index("ix_membership_club", "club_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    club_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clubs.id", ondelete="RESTRICT"), nullable=False
    )
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="contract")


class PlayerFieldConfidenceRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 018 — per-identity-field confidence score [0, 1]."""

    __tablename__ = "player_field_confidences"
    __table_args__ = (
        UniqueConstraint("player_id", "field_name", name="uq_field_confidence"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_field_confidence_range",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    field_name: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class IdentityResolutionRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 018 — recorded merge/reject decision between two player records."""

    __tablename__ = "identity_resolutions"
    __table_args__ = (
        Index("ix_resolution_primary", "primary_player_id"),
        Index("ix_resolution_secondary", "secondary_player_id"),
        CheckConstraint(
            "primary_player_id <> secondary_player_id",
            name="ck_identity_resolution_distinct_players",
        ),
        CheckConstraint("score >= 0 AND score <= 1", name="ck_identity_resolution_score"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    primary_player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="RESTRICT"), nullable=False
    )
    secondary_player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class LeagueStrengthRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "league_strengths"
    __table_args__ = (
        UniqueConstraint("competition_id", "season", "version", name="uq_league_strength"),
        CheckConstraint("index >= 0 AND index <= 1", name="ck_league_strength_range"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    competition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("competitions.id", ondelete="RESTRICT"), nullable=False
    )
    season: Mapped[int] = mapped_column(Integer, nullable=False)
    index: Mapped[float] = mapped_column(Float, nullable=False)
    methodology: Mapped[str] = mapped_column(String(128), nullable=False)


class RoleRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    formation_context: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(16), nullable=False, default="1")


class RoleRequirementRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "role_requirements"
    __table_args__ = (
        Index("ix_role_req_role_metric", "role_id", "metric_key"),
        CheckConstraint("weight >= 0 AND weight <= 1", name="ck_role_requirement_weight"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=False
    )
    metric_key: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    direction: Mapped[str] = mapped_column(String(32), nullable=False)
    target: Mapped[float] = mapped_column(Float, nullable=False)
    semantics: Mapped[str] = mapped_column(Text, nullable=False)


class MetricDefinitionRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "metric_definitions"

    id: Mapped[uuid.UUID] = uuid_pk()
    metric_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    family: Mapped[str] = mapped_column(String(32), nullable=False)
    units: Mapped[str] = mapped_column(String(32), nullable=False)
    aggregation: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    higher_is_better: Mapped[bool] = mapped_column(server_default="true", nullable=False)
    anchors: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)


class PlayerSeasonMetricRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "player_season_metrics"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "metric_key",
            "competition_id",
            "season",
            "game_state",
            "version",
            name="uq_player_season_metric",
        ),
        Index("ix_psm_player_season", "player_id", "season"),
        Index("ix_psm_role_season", "role_id", "season"),
        Index("ix_psm_metric_comp_season", "metric_key", "competition_id", "season"),
        CheckConstraint(
            "opponent_quality_index >= 0 AND opponent_quality_index <= 1",
            name="ck_psm_opponent_quality",
        ),
        CheckConstraint(
            "league_strength_index >= 0 AND league_strength_index <= 1",
            name="ck_psm_league_strength",
        ),
        CheckConstraint("minutes >= 0 AND samples >= 0", name="ck_psm_counts"),
        CheckConstraint("reliability >= 0 AND reliability <= 1", name="ck_psm_reliability"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_psm_confidence"),
        CheckConstraint("data_quality IN ('A', 'B', 'C', 'D')", name="ck_psm_data_quality"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    metric_key: Mapped[str] = mapped_column(String(64), nullable=False)
    competition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("competitions.id", ondelete="RESTRICT"), nullable=False
    )
    season: Mapped[int] = mapped_column(Integer, nullable=False)
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    game_state: Mapped[str] = mapped_column(String(32), nullable=False)
    opponent_quality_index: Mapped[float] = mapped_column(Float, nullable=False)
    league_strength_index: Mapped[float] = mapped_column(Float, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    per90: Mapped[float] = mapped_column(Float, nullable=False)
    deviation: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    samples: Mapped[int] = mapped_column(Integer, nullable=False)
    reliability: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    data_quality: Mapped[str] = mapped_column(String(1), nullable=False)


class DecisionRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "decisions"
    __table_args__ = (
        Index("ix_decision_club_player_role", "club_id", "player_id", "role_id"),
        Index("ix_decision_player", "player_id"),
        Index("ix_decision_model_created", "model_version", "created_at"),
        Index("ix_decision_tenant", "tenant_id"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_decision_tenant_idempotency"),
        CheckConstraint("score >= 0 AND score <= 1", name="ck_decision_score"),
        CheckConstraint("probability >= 0 AND probability <= 1", name="ck_decision_probability"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_decision_confidence"),
        CheckConstraint("rules_component >= 0 AND rules_component <= 1", name="ck_decision_rules"),
        CheckConstraint("model_component >= 0 AND model_component <= 1", name="ck_decision_model"),
        CheckConstraint("ci_low <= probability AND probability <= ci_high", name="ck_decision_ci"),
        CheckConstraint("data_quality IN ('A', 'B', 'C', 'D')", name="ck_decision_data_quality"),
        CheckConstraint(
            "(transfer_fee_minor IS NULL OR transfer_fee_minor >= 0) "
            "AND (wage_weekly_minor IS NULL OR wage_weekly_minor >= 0) "
            "AND (budget_limit_minor IS NULL OR budget_limit_minor >= 0)",
            name="ck_decision_context_nonnegative",
        ),
        CheckConstraint(
            "transfer_fee_minor IS NULL OR budget_limit_minor IS NULL "
            "OR transfer_fee_minor <= budget_limit_minor",
            name="ck_decision_fee_within_budget",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    club_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clubs.id", ondelete="RESTRICT"), nullable=False
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("players.id", ondelete="RESTRICT"), nullable=False
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    model_registry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_registry.id", ondelete="RESTRICT"), nullable=True
    )
    transfer_fee_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wage_weekly_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_limit_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    constraint_version: Mapped[str] = mapped_column(String(32), nullable=False, server_default="1")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    ci_low: Mapped[float] = mapped_column(Float, nullable=False)
    ci_high: Mapped[float] = mapped_column(Float, nullable=False)
    rules_component: Mapped[float] = mapped_column(Float, nullable=False)
    model_component: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    training_version: Mapped[str] = mapped_column(String(64), nullable=False)
    data_quality: Mapped[str] = mapped_column(String(1), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="final")


class DecisionEvidenceRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "decision_evidence"
    __table_args__ = (
        Index("ix_evidence_decision", "decision_id"),
        CheckConstraint(
            "opponent_quality_index >= 0 AND opponent_quality_index <= 1",
            name="ck_evidence_opponent_quality",
        ),
        CheckConstraint(
            "league_strength_index >= 0 AND league_strength_index <= 1",
            name="ck_evidence_league_strength",
        ),
        CheckConstraint("reliability >= 0 AND reliability <= 1", name="ck_evidence_reliability"),
        CheckConstraint("percentile >= 0 AND percentile <= 1", name="ck_evidence_percentile"),
        CheckConstraint("data_quality IN ('A', 'B', 'C', 'D')", name="ck_evidence_data_quality"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    decision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False
    )
    metric_key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    per90: Mapped[float] = mapped_column(Float, nullable=False)
    percentile: Mapped[float] = mapped_column(Float, nullable=False)
    game_state: Mapped[str] = mapped_column(String(32), nullable=False)
    opponent_quality_index: Mapped[float] = mapped_column(Float, nullable=False)
    league_strength_index: Mapped[float] = mapped_column(Float, nullable=False)
    reliability: Mapped[float] = mapped_column(Float, nullable=False)
    feature_importance: Mapped[float] = mapped_column(Float, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    data_quality: Mapped[str] = mapped_column(String(1), nullable=False)


class ModelRegistryRow(TimestampMixin, ProvenanceMixin, Base):
    __tablename__ = "model_registry"
    __table_args__ = (
        UniqueConstraint("model_name", "model_version", name="uq_model_name_version"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    training_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="candidate")
    params: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    metrics_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    artifact_uri: Mapped[str] = mapped_column(String(256), nullable=False, default="")


class LicenseRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 019 licensing ledger — machine-readable obligations per licence."""

    __tablename__ = "licenses"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    family: Mapped[str] = mapped_column(String(32), nullable=False)
    attribution_required: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    commercial_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    redistribution_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    share_alike: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ai_training_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    open_definition_conformant: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")


class ProviderRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 019 licensing ledger — data source entities (provider registry)."""

    __tablename__ = "providers"
    __table_args__ = (Index("ix_provider_verification", "verification"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(512), nullable=False)
    verification: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="unverified"
    )
    contact_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_ref: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")


class DatasetRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 019 licensing ledger — one concrete licensable data offering."""

    __tablename__ = "datasets"
    __table_args__ = (
        Index("ix_dataset_provider", "provider_id"),
        Index("ix_dataset_license", "license_id"),
        Index("ix_dataset_status", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("providers.id", ondelete="RESTRICT"), nullable=False
    )
    license_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("licenses.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    coverage: Mapped[str] = mapped_column(String(255), nullable=False)
    attribution: Mapped[str] = mapped_column(String(512), nullable=False)
    permitted_uses: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    export_restrictions: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="draft")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_ref: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")


class LineageRow(TimestampMixin, ProvenanceMixin, Base):
    """FAZ 019 lineage ledger — binds artifacts (raw/derived) to a dataset."""

    __tablename__ = "lineage_links"
    __table_args__ = (
        Index("ix_lineage_dataset", "dataset_id"),
        UniqueConstraint("artifact_type", "artifact_ref", name="uq_lineage_artifact"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    artifact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, server_default="system")


class ProvenanceHistoryRow(TimestampMixin, Base):
    """Append-only pre-change snapshots of licenses/providers/datasets.

    System audit table (constitution R2 allowlist), not derived football
    data — no ProvenanceMixin. Populated only by triggers (migration 0013);
    the application never inserts into this table directly.
    """

    __tablename__ = "provenance_history"
    __table_args__ = (
        Index("ix_provenance_history_entity", "entity_type", "entity_id", "created_at"),
        CheckConstraint(
            "entity_type IN ('license', 'provider', 'dataset')",
            name="ck_provenance_history_entity_type",
        ),
        {
            "comment": (
                "append-only (WORM): captures the pre-change row of licenses/"
                "providers/datasets before every UPDATE, so terms that applied "
                "to earlier ingestion are never lost. Same table-owner bypass "
                "caveat as audit_events (RISK-018)."
            )
        },
    )

    # server_default, not the shared uuid_pk() helper: rows here are only
    # ever created by DB triggers via raw SQL, which never go through the
    # ORM's Python-side default.
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)


class RawManifestRow(TimestampMixin, ProvenanceMixin, Base):
    """Immutable manifest for a raw object before canonical processing."""

    __tablename__ = "raw_manifests"
    __table_args__ = (
        UniqueConstraint("object_key", name="uq_raw_manifest_object_key"),
        Index("ix_raw_manifest_dataset", "dataset_id"),
        CheckConstraint("byte_size >= 0", name="ck_raw_manifest_byte_size"),
        CheckConstraint("immutable IS TRUE", name="ck_raw_manifest_immutable"),
        {
            "comment": (
                "append-only (WORM): UPDATE/DELETE/TRUNCATE blocked; same "
                "table-owner bypass caveat as audit_events (RISK-018)"
            )
        },
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provider_version: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    immutable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class IngestionRunRow(TimestampMixin, ProvenanceMixin, Base):
    """One recorded attempt to land one raw artifact (FAZ 021).

    Append-succeeded only; states follow the ingestion state machine in
    ``domain/ingestion`` (the CHECK constraint below mirrors it). A run that
    never reached a success state can never be mistaken for a landed
    artifact by later analytics.
    """

    __tablename__ = "ingestion_runs"
    __table_args__ = (
        UniqueConstraint("dataset_id", "object_key", name="uq_ingestion_run_key"),
        Index("ix_ingestion_run_state", "state", "created_at"),
        CheckConstraint(
            "state IN ('discovered', 'fetched', 'validated', 'stored', "
            "'ready_for_normalization', 'license_denied', 'fetch_failed', "
            "'validation_failed', 'checksum_failed', 'storage_failed')",
            name="ck_ingestion_run_state",
        ),
        CheckConstraint(
            "byte_size IS NULL OR byte_size >= 0",
            name="ck_ingestion_run_byte_size",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, server_default="ingest")
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    byte_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    media_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    resource_ref: Mapped[str] = mapped_column(String(512), nullable=False, server_default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DatasetCapabilityRow(TimestampMixin, ProvenanceMixin, Base):
    """Zero-vs-unknown-preserving data-availability fact for a dataset (FAZ 21).

    ``status`` is the four-way ``AvailabilityStatus`` and ``count`` is
    nullable: ``count IS NULL`` with a status that is not ``PROVIDED`` means
    "unknown", never "zero" — the invariant later analytics rely on (missing
    statistics are not zero statistics). A ``season_id`` scoped row requires a
    ``competition_id`` (the same edition-grain rule as ADR-021).
    """

    __tablename__ = "dataset_capabilities"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id",
            "capability",
            "competition_id",
            "season_id",
            name="uq_dataset_capability_scope",
        ),
        Index("ix_dataset_capability_dataset", "dataset_id"),
        CheckConstraint(
            "capability IN ('basic_match_data', 'player_appearances', 'event_data', "
            "'shot_data', 'tracking_data', 'video', 'scout_reports', 'physical_data')",
            name="ck_dataset_capability_kind",
        ),
        CheckConstraint(
            "status IN ('provided', 'not_provided', 'unknown', 'not_applicable')",
            name="ck_dataset_capability_status",
        ),
        CheckConstraint(
            "count IS NULL OR count >= 0",
            name="ck_dataset_capability_count",
        ),
        CheckConstraint(
            "competition_id IS NOT NULL OR season_id IS NULL",
            name="ck_dataset_capability_season_scope",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    capability: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    competition_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("competitions.id", ondelete="RESTRICT"), nullable=True
    )
    season_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("seasons.id", ondelete="RESTRICT"), nullable=True
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
