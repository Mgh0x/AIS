"""bind users to tenant boundaries

Revision ID: 0005
Revises: 420121374128
Create Date: 2026-08-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "420121374128"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("jti", name="uq_auth_session_jti"),
    )
    op.create_index("ix_auth_session_user_jti", "auth_sessions", ["user_id", "jti"])
    op.add_column(
        "providers",
        sa.Column("verification_ref", sa.String(length=255), server_default="", nullable=False),
    )
    op.add_column(
        "decisions",
        sa.Column("model_registry_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_decisions_model_registry_id_model_registry",
        "decisions",
        "model_registry",
        ["model_registry_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_table(
        "tenant_memberships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("role_name", sa.String(length=32), nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tenant_memberships")),
        sa.UniqueConstraint("user_id", "tenant_id", name="uq_tenant_membership"),
        sa.CheckConstraint(
            "role_name IN ('scout', 'analyst', 'lead', 'admin', 'platform_admin')",
            name="ck_tenant_memberships_role_name",
        ),
    )
    op.create_index(
        "ix_tenant_membership_tenant_user",
        "tenant_memberships",
        ["tenant_id", "user_id"],
    )
    checks = (
        (
            "players",
            "ck_players_duplicate_of_not_self",
            "duplicate_of IS NULL OR duplicate_of <> id",
        ),
        (
            "player_memberships",
            "ck_player_membership_dates",
            "end_date IS NULL OR end_date >= start_date",
        ),
        (
            "player_field_confidences",
            "ck_field_confidence_range",
            "confidence >= 0 AND confidence <= 1",
        ),
        (
            "identity_resolutions",
            "ck_identity_resolution_distinct_players",
            "primary_player_id <> secondary_player_id",
        ),
        ("identity_resolutions", "ck_identity_resolution_score", "score >= 0 AND score <= 1"),
        ("league_strengths", "ck_league_strength_range", "index >= 0 AND index <= 1"),
        ("role_requirements", "ck_role_requirement_weight", "weight >= 0 AND weight <= 1"),
        (
            "player_season_metrics",
            "ck_psm_opponent_quality",
            "opponent_quality_index >= 0 AND opponent_quality_index <= 1",
        ),
        (
            "player_season_metrics",
            "ck_psm_league_strength",
            "league_strength_index >= 0 AND league_strength_index <= 1",
        ),
        ("player_season_metrics", "ck_psm_counts", "minutes >= 0 AND samples >= 0"),
        ("player_season_metrics", "ck_psm_reliability", "reliability >= 0 AND reliability <= 1"),
        ("player_season_metrics", "ck_psm_confidence", "confidence >= 0 AND confidence <= 1"),
        ("player_season_metrics", "ck_psm_data_quality", "data_quality IN ('A', 'B', 'C', 'D')"),
        ("decisions", "ck_decision_score", "score >= 0 AND score <= 1"),
        ("decisions", "ck_decision_probability", "probability >= 0 AND probability <= 1"),
        ("decisions", "ck_decision_confidence", "confidence >= 0 AND confidence <= 1"),
        ("decisions", "ck_decision_rules", "rules_component >= 0 AND rules_component <= 1"),
        ("decisions", "ck_decision_model", "model_component >= 0 AND model_component <= 1"),
        ("decisions", "ck_decision_ci", "ci_low <= probability AND probability <= ci_high"),
        ("decisions", "ck_decision_data_quality", "data_quality IN ('A', 'B', 'C', 'D')"),
        (
            "decision_evidence",
            "ck_evidence_opponent_quality",
            "opponent_quality_index >= 0 AND opponent_quality_index <= 1",
        ),
        (
            "decision_evidence",
            "ck_evidence_league_strength",
            "league_strength_index >= 0 AND league_strength_index <= 1",
        ),
        ("decision_evidence", "ck_evidence_reliability", "reliability >= 0 AND reliability <= 1"),
        ("decision_evidence", "ck_evidence_percentile", "percentile >= 0 AND percentile <= 1"),
        ("decision_evidence", "ck_evidence_data_quality", "data_quality IN ('A', 'B', 'C', 'D')"),
    )
    for table, name, expression in checks:
        op.create_check_constraint(name, table, expression)


def downgrade() -> None:
    op.drop_index("ix_auth_session_user_jti", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_column("providers", "verification_ref")
    checks = (
        ("decision_evidence", "ck_evidence_data_quality"),
        ("decision_evidence", "ck_evidence_percentile"),
        ("decision_evidence", "ck_evidence_reliability"),
        ("decision_evidence", "ck_evidence_league_strength"),
        ("decision_evidence", "ck_evidence_opponent_quality"),
        ("decisions", "ck_decision_data_quality"),
        ("decisions", "ck_decision_ci"),
        ("decisions", "ck_decision_model"),
        ("decisions", "ck_decision_rules"),
        ("decisions", "ck_decision_confidence"),
        ("decisions", "ck_decision_probability"),
        ("decisions", "ck_decision_score"),
        ("player_season_metrics", "ck_psm_data_quality"),
        ("player_season_metrics", "ck_psm_confidence"),
        ("player_season_metrics", "ck_psm_reliability"),
        ("player_season_metrics", "ck_psm_counts"),
        ("player_season_metrics", "ck_psm_league_strength"),
        ("player_season_metrics", "ck_psm_opponent_quality"),
        ("role_requirements", "ck_role_requirement_weight"),
        ("league_strengths", "ck_league_strength_range"),
        ("identity_resolutions", "ck_identity_resolution_score"),
        ("identity_resolutions", "ck_identity_resolution_distinct_players"),
        ("player_field_confidences", "ck_field_confidence_range"),
        ("player_memberships", "ck_player_membership_dates"),
        ("players", "ck_players_duplicate_of_not_self"),
    )
    for table, name in checks:
        op.drop_constraint(name, table, type_="check")
    op.drop_constraint(
        "fk_decisions_model_registry_id_model_registry",
        "decisions",
        type_="foreignkey",
    )
    op.drop_column("decisions", "model_registry_id")
    op.drop_index("ix_tenant_membership_tenant_user", table_name="tenant_memberships")
    op.drop_table("tenant_memberships")
