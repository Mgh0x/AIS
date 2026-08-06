"""trigram index for player full_name/nationality search

Revision ID: 0010
Revises: 0009
Create Date: 2026-08-06

Phase 020 remediation follow-up (H-010 gap noted during independent
re-verification): ``SQLPlayerRepository.list`` filters with
``full_name ILIKE '%q%'`` / ``nationality ILIKE '%q%'`` with no supporting
index, forcing a sequential scan on every search request. Adds a GIN
trigram index on both columns so ``ILIKE '%...%'`` can use an index scan.
Declared identically in ``PlayerRow.__table_args__`` so ``alembic check``
sees no drift. This does not change query semantics, only its plan.
"""

from __future__ import annotations

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    op.create_index(
        "ix_players_full_name_trgm",
        "players",
        ["full_name"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"full_name": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_players_nationality_trgm",
        "players",
        ["nationality"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"nationality": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_players_nationality_trgm", table_name="players")
    op.drop_index("ix_players_full_name_trgm", table_name="players")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm;")
