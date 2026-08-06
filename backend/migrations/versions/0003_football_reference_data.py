"""football reference data + provenance schema materialization

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-06

FAZ 017 (Football Reference Data): materializes the football-universe
reference tables and enriches the existing competition/club tables the
decision pipeline depends on:

  * ``federations`` (FIFA -> confederations -> national associations, FIFA
    statutes hierarchy, ADR-013 / R2026-015)
  * ``countries`` (ISO 3166-1 alpha-3, linked to its national association)
  * ``seasons`` / ``stages`` (competition structure decomposed per season:
    league phase, group stage, knockout rounds; a competition's structure is
    not hard-coded as rules on the competition row)
  * ``venues`` (home grounds; ``is_neutral`` true for neutral-venue fixtures)
  * ``positions`` (canonical on-pitch taxonomy — GK/CB/RW..., deliberately
    distinct from versioned tactical ``roles``)
  * ``provider_ids`` (generic external-id mapping; the seam FAZ 019 adapters
    and FAZ 022+ providers consume)
  * extended ``competitions`` (federation + gender) and ``clubs``
    (venue/country/founded/is_national; ``competition_id`` becomes nullable
    so international squads can be stored without a league)

It ALSO materializes the already-declared FAZ 019 licensing-ledger ORM models
(``licenses``, ``providers``, ``datasets``, ``lineage_links``). Those models
predate this revision but were never migrated, so ``alembic check`` would
otherwise report standing drift forever (ADR-012: one metadata, migrations in
lockstep with models).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------ federations
    op.create_table(
        "federations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["parent_id"], ["federations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_federations")),
        sa.UniqueConstraint("code", name=op.f("uq_federations_code")),
    )
    op.create_table(
        "countries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=3), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("federation_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["federation_id"],
            ["federations.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_countries")),
        sa.UniqueConstraint("code", name=op.f("uq_countries_code")),
    )
    # ------------------------------------------------------------ competitions
    op.add_column("competitions", sa.Column("federation_id", sa.Uuid(), nullable=True))
    op.add_column(
        "competitions",
        sa.Column("gender", sa.String(length=8), server_default="male", nullable=False),
    )
    op.create_foreign_key(
        op.f("fk_competitions_federation_id_federations"),
        "competitions",
        "federations",
        ["federation_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    # ------------------------------------------------------------------ venues
    op.create_table(
        "venues",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("city", sa.String(length=64), nullable=True),
        sa.Column("country_id", sa.Uuid(), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("is_neutral", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["country_id"],
            ["countries.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_venues")),
    )
    # ----------------------------------------------------------------- seasons
    op.create_table(
        "seasons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("competition_id", sa.Uuid(), nullable=False),
        sa.Column("season_year", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["competition_id"],
            ["competitions.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_seasons")),
        sa.UniqueConstraint("competition_id", "season_year", name="uq_season_comp_year"),
    )
    op.create_table(
        "stages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("season_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("stage_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stages")),
        sa.UniqueConstraint("season_id", "stage_order", name="uq_stage_season_order"),
    )
    # --------------------------------------------------------------- positions
    op.create_table(
        "positions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("line", sa.String(length=32), nullable=False),
        sa.Column("side", sa.String(length=16), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_positions")),
        sa.UniqueConstraint("code", name=op.f("uq_positions_code")),
    )
    # ------------------------------------------------------------ provider_ids
    op.create_table(
        "provider_ids",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_key", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_ids")),
        sa.UniqueConstraint("entity_type", "entity_id", "provider", name="uq_provider_id_entity"),
        sa.UniqueConstraint("provider", "entity_type", "provider_key", name="uq_provider_id_key"),
    )
    op.create_index(
        "ix_provider_id_lookup",
        "provider_ids",
        ["provider", "entity_type", "provider_key"],
        unique=False,
    )
    # -------------------------------------------------------------------- clubs
    op.add_column("clubs", sa.Column("venue_id", sa.Uuid(), nullable=True))
    op.add_column("clubs", sa.Column("country_id", sa.Uuid(), nullable=True))
    op.add_column("clubs", sa.Column("founded_year", sa.Integer(), nullable=True))
    op.add_column(
        "clubs",
        sa.Column("is_national", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_foreign_key(
        op.f("fk_clubs_country_id_countries"),
        "clubs",
        "countries",
        ["country_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        op.f("fk_clubs_venue_id_venues"),
        "clubs",
        "venues",
        ["venue_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.alter_column(
        "clubs",
        "competition_id",
        existing_type=sa.Uuid(),
        nullable=True,
        existing_server_default=False,
    )
    # --------------------------------------------------- FAZ 019 licensing-ledger
    op.create_table(
        "licenses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("family", sa.String(length=32), nullable=False),
        sa.Column("attribution_required", sa.Boolean(), nullable=True),
        sa.Column("commercial_allowed", sa.Boolean(), nullable=True),
        sa.Column("redistribution_allowed", sa.Boolean(), nullable=True),
        sa.Column("share_alike", sa.Boolean(), nullable=True),
        sa.Column("ai_training_allowed", sa.Boolean(), nullable=True),
        sa.Column("open_definition_conformant", sa.Boolean(), nullable=True),
        sa.Column("url", sa.String(length=512), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licenses")),
        sa.UniqueConstraint("code", name=op.f("uq_licenses_code")),
    )
    op.create_table(
        "providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("canonical_url", sa.String(length=512), nullable=False),
        sa.Column("verification", sa.String(length=16), nullable=False),
        sa.Column("contact_email", sa.String(length=254), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_providers")),
        sa.UniqueConstraint("name", name=op.f("uq_providers_name")),
    )
    op.create_index("ix_provider_verification", "providers", ["verification"], unique=False)
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("license_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("coverage", sa.String(length=255), nullable=False),
        sa.Column("attribution", sa.String(length=512), nullable=False),
        sa.Column(
            "permitted_uses",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "export_restrictions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_ref", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["license_id"], ["licenses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["provider_id"], ["providers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datasets")),
        sa.UniqueConstraint("name", name=op.f("uq_datasets_name")),
    )
    op.create_index("ix_dataset_license", "datasets", ["license_id"], unique=False)
    op.create_index("ix_dataset_provider", "datasets", ["provider_id"], unique=False)
    op.create_index("ix_dataset_status", "datasets", ["status"], unique=False)
    op.create_table(
        "lineage_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("artifact_type", sa.String(length=32), nullable=False),
        sa.Column("artifact_ref", sa.String(length=255), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lineage_links")),
        sa.UniqueConstraint("artifact_type", "artifact_ref", name="uq_lineage_artifact"),
    )
    op.create_index("ix_lineage_dataset", "lineage_links", ["dataset_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_lineage_dataset", table_name="lineage_links")
    op.drop_table("lineage_links")
    op.drop_index("ix_dataset_status", table_name="datasets")
    op.drop_index("ix_dataset_provider", table_name="datasets")
    op.drop_index("ix_dataset_license", table_name="datasets")
    op.drop_table("datasets")
    op.drop_index("ix_provider_verification", table_name="providers")
    op.drop_table("providers")
    op.drop_table("licenses")
    op.alter_column(
        "clubs",
        "competition_id",
        existing_type=sa.Uuid(),
        nullable=False,
        existing_server_default=False,
    )
    op.drop_constraint(op.f("fk_clubs_venue_id_venues"), "clubs", type_="foreignkey")
    op.drop_constraint(op.f("fk_clubs_country_id_countries"), "clubs", type_="foreignkey")
    op.drop_column("clubs", "is_national")
    op.drop_column("clubs", "founded_year")
    op.drop_column("clubs", "country_id")
    op.drop_column("clubs", "venue_id")
    op.drop_index("ix_provider_id_lookup", table_name="provider_ids")
    op.drop_table("provider_ids")
    op.drop_table("positions")
    op.drop_table("stages")
    op.drop_table("seasons")
    op.drop_table("venues")
    op.drop_constraint(
        op.f("fk_competitions_federation_id_federations"),
        "competitions",
        type_="foreignkey",
    )
    op.drop_column("competitions", "gender")
    op.drop_column("competitions", "federation_id")
    op.drop_table("countries")
    op.drop_table("federations")
