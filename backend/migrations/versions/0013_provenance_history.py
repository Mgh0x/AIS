"""append-only history for licenses/providers/datasets (governance versioning)

Revision ID: 0013
Revises: 0012
Create Date: 2026-08-07

Phase 020 remediation (H-007 remainder): ``verify_dataset``/``verify_provider``
and the license/dataset save paths update ``licenses``/``providers``/``datasets``
rows in place. The stated risk is that "in-place changes erase the terms that
applied to earlier ingestion" — once a license or dataset row is changed
(re-verified, terms corrected), there is no way to recover what it looked
like when an earlier decision or raw manifest was actually created under it.

A full versioned-governance redesign (every write creates a new immutable
version; decisions/manifests reference a specific version id) would fix this
more completely but changes read/write contracts across the API and
application layer — schema+API redesign, not a bug fix, out of scope here.

This migration adds the smaller, contained fix that directly closes the
stated risk without touching any application code path: a BEFORE UPDATE
trigger on each of the three tables that copies the pre-change row into an
append-only ``provenance_history`` table (JSONB snapshot, same pattern this
codebase already uses for ``audit_events.before``/``after``). Nothing in
``application/provenance.py`` needs to change — every update is now
recoverable after the fact, transparently. ``provenance_history`` itself is
WORM-protected the same way ``audit_events``/``raw_manifests`` are (0002,
0009): scout_app gets SELECT/INSERT only, no UPDATE/DELETE/TRUNCATE, and the
usual table-owner bypass caveat applies (RISK-018).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

_CAPTURE_FN = "capture_provenance_history"
_GUARD_FN = "guard_provenance_history_immutable"
_TRACKED_TABLES = ("licenses", "providers", "datasets")


def upgrade() -> None:
    op.create_table(
        "provenance_history",
        # server_default (not the codebase's usual client-side uuid_pk()):
        # rows here are only ever created by the triggers below, which INSERT
        # via raw SQL and never go through the ORM, so a Python-side default
        # would never fire.
        sa.Column("id", sa.Uuid(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("entity_type", sa.String(length=16), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provenance_history")),
        sa.CheckConstraint(
            "entity_type IN ('license', 'provider', 'dataset')",
            name="ck_provenance_history_entity_type",
        ),
        comment=(
            "append-only (WORM): captures the pre-change row of licenses/"
            "providers/datasets before every UPDATE, so terms that applied "
            "to earlier ingestion are never lost. Same table-owner bypass "
            "caveat as audit_events (RISK-018)."
        ),
    )
    op.create_index(
        "ix_provenance_history_entity",
        "provenance_history",
        ["entity_type", "entity_id", "created_at"],
    )

    # -- capture trigger: fires on the tracked tables, writes to the history table
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_CAPTURE_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            INSERT INTO provenance_history (entity_type, entity_id, snapshot)
            VALUES (TG_ARGV[0], OLD.id, to_jsonb(OLD));
            RETURN NEW;
        END;
        $$;
        """
    )
    entity_type_by_table = {"licenses": "license", "providers": "provider", "datasets": "dataset"}
    for table in _TRACKED_TABLES:
        entity_type = entity_type_by_table[table]
        op.execute(
            f"CREATE TRIGGER trg_{table}_history "
            f"BEFORE UPDATE ON {table} FOR EACH ROW "
            f"EXECUTE FUNCTION {_CAPTURE_FN}('{entity_type}');"
        )

    # -- WORM guard on provenance_history itself, same pattern as 0002/0009
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_GUARD_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'provenance_history is append-only (WORM): % is forbidden', TG_OP
                USING ERRCODE = '55000';
        END;
        $$;
        """
    )
    op.execute(
        f"CREATE TRIGGER trg_provenance_history_block_update "
        f"BEFORE UPDATE ON provenance_history FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        f"CREATE TRIGGER trg_provenance_history_block_delete "
        f"BEFORE DELETE ON provenance_history FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        f"CREATE TRIGGER trg_provenance_history_block_truncate "
        f"BEFORE TRUNCATE ON provenance_history FOR EACH STATEMENT EXECUTE FUNCTION {_GUARD_FN}();"
    )

    # -- least-privilege (FAZ 020, RISK-018): migration 0011's default-privilege
    # rule already granted scout_app full DML on this brand-new table; narrow
    # it to SELECT/INSERT only, matching audit_events/raw_manifests.
    op.execute("REVOKE UPDATE, DELETE ON provenance_history FROM scout_app;")


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_provenance_history_block_truncate ON provenance_history;"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_provenance_history_block_delete ON provenance_history;"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_provenance_history_block_update ON provenance_history;"
    )
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}();")
    for table in _TRACKED_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_history ON {table};")
    op.execute(f"DROP FUNCTION IF EXISTS {_CAPTURE_FN}();")
    op.drop_index("ix_provenance_history_entity", table_name="provenance_history")
    op.drop_table("provenance_history")
