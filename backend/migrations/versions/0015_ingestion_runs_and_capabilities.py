"""ingestion runs + dataset capabilities (FAZ 021 open-data ingestion contract)

Revision ID: 0015
Revises: 0014
Create Date: 2026-08-07

FAZ 021 (Open Data Ingestion Contract) records, for every raw-artifact
ingestion attempt, an explicit state-machine run, and keeps the dataset
capability register (zero-vs-unknown-preserving availability facts) that
later analytics use to describe data tiers.

- ``ingestion_runs`` — one row per attempt to land one raw artifact. The
  ``state`` CHECK mirrors the domain state machine; a run that never reached
  a success state can never be mistaken for a landed artifact. Rows are
  update-in-place (runs advance through states), so this table is *not*
  WORM — unlike the manifests themselves, which stay append-only in
  ``raw_manifests`` (0009).
- ``dataset_capabilities`` — availability facts keyed by (dataset_id,
  capability, competition_id, season_id). ``count`` is nullable on purpose:
  ``count IS NULL`` + a non-``PROVIDED`` status means "unknown", never
  "zero" (FAZ 021 zero-vs-unknown rule). The CHECK constraints pin the
  capability/status vocabularies and require a competition scope whenever a
  season is set (same edition-grain rule as ADR-021).

Additive by design: no existing table is modified, satisfying the ROADMAP
row-21 rollback criterion (the adapter/contract is disable-able without data
loss). Both new tables are normal DML tables for the app role; migration
0011's default privileges already grant scout_app their DML.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.String(length=512), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column(
            "purpose",
            sa.String(length=32),
            nullable=False,
            server_default="ingest",
        ),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=True),
        sa.Column("media_type", sa.String(length=128), nullable=True),
        sa.Column("provider_version", sa.String(length=128), nullable=True),
        sa.Column("resource_ref", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("warning", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingestion_runs")),
        sa.UniqueConstraint("dataset_id", "object_key", name="uq_ingestion_run_key"),
        sa.CheckConstraint(
            "state IN ('discovered', 'fetched', 'validated', 'stored', "
            "'ready_for_normalization', 'license_denied', 'fetch_failed', "
            "'validation_failed', 'checksum_failed', 'storage_failed')",
            name="ck_ingestion_run_state",
        ),
        sa.CheckConstraint(
            "byte_size IS NULL OR byte_size >= 0",
            name="ck_ingestion_run_byte_size",
        ),
    )
    op.create_index("ix_ingestion_run_state", "ingestion_runs", ["state", "created_at"])

    op.create_table(
        "dataset_capabilities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("capability", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("count", sa.Integer(), nullable=True),
        sa.Column("competition_id", sa.Uuid(), nullable=True),
        sa.Column("season_id", sa.Uuid(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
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
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_capabilities")),
        sa.UniqueConstraint(
            "dataset_id",
            "capability",
            "competition_id",
            "season_id",
            name="uq_dataset_capability_scope",
        ),
        sa.CheckConstraint(
            "capability IN ('basic_match_data', 'player_appearances', 'event_data', "
            "'shot_data', 'tracking_data', 'video', 'scout_reports', 'physical_data')",
            name="ck_dataset_capability_kind",
        ),
        sa.CheckConstraint(
            "status IN ('provided', 'not_provided', 'unknown', 'not_applicable')",
            name="ck_dataset_capability_status",
        ),
        sa.CheckConstraint("count IS NULL OR count >= 0", name="ck_dataset_capability_count"),
        sa.CheckConstraint(
            "competition_id IS NOT NULL OR season_id IS NULL",
            name="ck_dataset_capability_season_scope",
        ),
    )
    op.create_index("ix_dataset_capability_dataset", "dataset_capabilities", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_dataset_capability_dataset", table_name="dataset_capabilities")
    op.drop_table("dataset_capabilities")
    op.drop_index("ix_ingestion_run_state", table_name="ingestion_runs")
    op.drop_table("ingestion_runs")
