"""validate provider_ids.entity_id against its entity_type's table

Revision ID: 0012
Revises: 0011
Create Date: 2026-08-07

Phase 020 remediation (RISK-025): ``provider_ids.entity_id`` is a
polymorphic UUID with no native foreign key — Postgres has no direct FK
syntax for "this column references one of N different tables depending on
another column's value." A typed bridge-table-per-entity redesign would fix
this more completely but touches the application layer broadly (a schema
redesign, not a bug fix) and is out of scope for this pass.

Instead this migration adds the standard Postgres pattern for polymorphic
association integrity: a BEFORE INSERT/UPDATE trigger that looks up the
correct table for ``NEW.entity_type`` (matching
``scout.domain.reference.entities.ReferenceEntityType``) and raises unless
``NEW.entity_id`` actually exists there. This closes the finding as stated
("orphaned or misdirected provider IDs are not store-preventable") — a row
can no longer be inserted or repointed to a non-existent or wrong-type
entity. It does not add cascade-delete behavior (deleting a player does not
currently clean up its provider_ids rows) — that is a distinct concern from
insert-time validation and is not attempted here.
"""

from __future__ import annotations

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_GUARD_FN = "guard_provider_ids_entity_reference"

# Must match scout.domain.reference.entities.ReferenceEntityType exactly.
_ENTITY_TABLES = {
    "competition": "competitions",
    "season": "seasons",
    "club": "clubs",
    "player": "players",
    "venue": "venues",
    "country": "countries",
}


def upgrade() -> None:
    when_clauses = "\n".join(
        f"WHEN '{entity_type}' THEN "
        f"EXISTS (SELECT 1 FROM {table} WHERE id = NEW.entity_id)"
        for entity_type, table in _ENTITY_TABLES.items()
    )
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_GUARD_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            found boolean;
        BEGIN
            found := CASE NEW.entity_type
                {when_clauses}
                ELSE FALSE
            END;
            IF NOT found THEN
                RAISE EXCEPTION
                    'provider_ids: no % row with id % (entity_type=%)',
                    NEW.entity_type, NEW.entity_id, NEW.entity_type
                    USING ERRCODE = '23503';  -- foreign_key_violation
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"CREATE TRIGGER trg_provider_ids_entity_reference "
        f"BEFORE INSERT OR UPDATE OF entity_type, entity_id ON provider_ids "
        f"FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_provider_ids_entity_reference ON provider_ids;")
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}();")
