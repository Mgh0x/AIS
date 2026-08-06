"""raw_manifests store-level immutability (WORM)

Revision ID: 0009
Revises: 0008
Create Date: 2026-08-06

Phase 020 remediation follow-up (H-012 gap noted during independent
re-verification): ``raw_manifests.immutable`` was only guarded by an
application-layer check in ``save_raw_manifest`` (raise on existing id) plus
a ``CHECK (immutable IS TRUE)`` constraint on that one column. Nothing
stopped a normal ``UPDATE raw_manifests SET content_sha256 = ...`` from any
other writer. This mirrors the exact pattern already accepted for
``audit_events`` (migration 0002): BEFORE UPDATE/DELETE/TRUNCATE triggers
that raise unconditionally, closing the same table-owner caveat documented
for audit_events (RISK-018) rather than introducing a new one.
"""

from __future__ import annotations

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_GUARD_FN = "guard_raw_manifests_immutable"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_GUARD_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'raw_manifests is append-only (WORM): % is forbidden', TG_OP
                USING ERRCODE = '55000';
        END;
        $$;
        """
    )
    op.execute(
        f"CREATE TRIGGER trg_raw_manifests_block_update "
        f"BEFORE UPDATE ON raw_manifests FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        f"CREATE TRIGGER trg_raw_manifests_block_delete "
        f"BEFORE DELETE ON raw_manifests FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        f"CREATE TRIGGER trg_raw_manifests_block_truncate "
        f"BEFORE TRUNCATE ON raw_manifests FOR EACH STATEMENT EXECUTE FUNCTION {_GUARD_FN}();"
    )
    op.execute(
        "COMMENT ON TABLE raw_manifests IS "
        "'append-only (WORM): UPDATE/DELETE/TRUNCATE blocked; "
        "same table-owner bypass caveat as audit_events (RISK-018)';"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_raw_manifests_block_update ON raw_manifests;")
    op.execute("DROP TRIGGER IF EXISTS trg_raw_manifests_block_delete ON raw_manifests;")
    op.execute("DROP TRIGGER IF EXISTS trg_raw_manifests_block_truncate ON raw_manifests;")
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}();")
    op.execute("COMMENT ON TABLE raw_manifests IS NULL;")
