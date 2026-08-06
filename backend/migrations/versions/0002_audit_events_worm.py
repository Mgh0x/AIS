"""audit_events write-once enforcement (WORM)

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-06

SR-15-01 / RISK-018 (FAZ 015 follow-up): the audit trail's immutability was
app-surface only. This migration makes the store reject UPDATE/DELETE on
``audit_events`` unconditionally, via BEFORE triggers that raise. Privilege
REVOKEs are ineffective while the app role owns the tables (owners can always
re-grant), so triggers are the enforceable layer — they apply to every writer,
including the owner. Chain-head signing/anchoring (periodic publication of the
latest ``event_hash``) needs key management and remains a tracked follow-up.

The ``updated_at`` column still exists (ADR-007 R2 mixin) but nothing can
change it: the trigger blocks UPDATE entirely.

"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_GUARD_FN = "guard_audit_events_immutable"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_GUARD_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only (WORM): % is forbidden', TG_OP
                USING ERRCODE = '55000';  -- object_not_in_prerequisite_state
        END;
        $$;
        """
    )
    op.execute(
        f"CREATE TRIGGER trg_audit_events_block_update "
        f"BEFORE UPDATE ON audit_events FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        f"CREATE TRIGGER trg_audit_events_block_delete "
        f"BEFORE DELETE ON audit_events FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )
    # TRUNCATE is a table-level statement: it bypasses per-row triggers, so a
    # statement-level BEFORE TRUNCATE trigger closes that wipe path as well.
    op.execute(
        f"CREATE TRIGGER trg_audit_events_block_truncate "
        f"BEFORE TRUNCATE ON audit_events FOR EACH STATEMENT EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        "COMMENT ON TABLE audit_events IS 'append-only (WORM): UPDATE/DELETE/TRUNCATE blocked';"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_block_update ON audit_events;")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_block_delete ON audit_events;")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_block_truncate ON audit_events;")
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}();")
    op.execute("COMMENT ON TABLE audit_events IS NULL;")
