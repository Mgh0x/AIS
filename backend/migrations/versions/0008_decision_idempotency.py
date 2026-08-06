"""tenant-scoped decision idempotency keys

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("decisions", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.create_unique_constraint(
        "uq_decision_tenant_idempotency",
        "decisions",
        ["tenant_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_decision_tenant_idempotency", "decisions", type_="unique")
    op.drop_column("decisions", "idempotency_key")
