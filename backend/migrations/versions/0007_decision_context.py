"""persist financial decision context

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("decisions", sa.Column("transfer_fee_minor", sa.Integer(), nullable=True))
    op.add_column("decisions", sa.Column("wage_weekly_minor", sa.Integer(), nullable=True))
    op.add_column("decisions", sa.Column("budget_limit_minor", sa.Integer(), nullable=True))
    op.add_column(
        "decisions",
        sa.Column("constraint_version", sa.String(length=32), server_default="1", nullable=False),
    )
    op.create_check_constraint(
        "ck_decision_context_nonnegative",
        "decisions",
        "(transfer_fee_minor IS NULL OR transfer_fee_minor >= 0) AND "
        "(wage_weekly_minor IS NULL OR wage_weekly_minor >= 0) AND "
        "(budget_limit_minor IS NULL OR budget_limit_minor >= 0)",
    )
    op.create_check_constraint(
        "ck_decision_fee_within_budget",
        "decisions",
        "transfer_fee_minor IS NULL OR budget_limit_minor IS NULL OR "
        "transfer_fee_minor <= budget_limit_minor",
    )


def downgrade() -> None:
    op.drop_constraint("ck_decision_fee_within_budget", "decisions", type_="check")
    op.drop_constraint("ck_decision_context_nonnegative", "decisions", type_="check")
    op.drop_column("decisions", "constraint_version")
    op.drop_column("decisions", "budget_limit_minor")
    op.drop_column("decisions", "wage_weekly_minor")
    op.drop_column("decisions", "transfer_fee_minor")
