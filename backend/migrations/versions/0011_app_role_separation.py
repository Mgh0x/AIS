"""least-privilege app role, separate from the migration/table-owning role

Revision ID: 0011
Revises: 0010
Create Date: 2026-08-06

Phase 020 remediation (RISK-018 / H-005): the independent audit reproduced
that the application role, because it also owned every table (the default
under a fresh ``postgres`` image with only ``POSTGRES_USER`` set), could
``ALTER TABLE audit_events DISABLE TRIGGER USER`` and tamper with the WORM
audit trail — the same caveat the ``0002`` migration's own docstring already
flagged and RISK_REGISTER.md tracked as a required pre-production blocker.

This migration creates a non-superuser ``scout_app`` role that owns nothing.
It is granted ordinary DML on every current table except the WORM tables
(``audit_events``, ``raw_manifests``), which get SELECT/INSERT only — the app
never needs UPDATE/DELETE on either, so this is not just a permission
workaround, it matches actual required access. Critically, ``scout_app`` is
never granted table ownership or the ability to alter/disable triggers, so it
cannot bypass the WORM protection the way the owning role could.

``ALTER DEFAULT PRIVILEGES`` covers tables the *migration* role creates in the
future, so new migrations do not need to remember to re-grant. It does not
know which future tables are WORM tables — any future append-only table must
add its own explicit ``REVOKE UPDATE, DELETE ... FROM scout_app`` in the
migration that creates it, exactly as this one does for the two that exist
today. This is a documented discipline gap, not a silent one (RISK_REGISTER
RISK-018).

Password: ``SC_APP_ROLE_PASSWORD`` env var if set at migration time, else the
same dev-only convention already used elsewhere in this repo
(``scout-app-dev-only`` — never valid outside local development; production
deployments must set the real value before running this migration).
"""

from __future__ import annotations

import os

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

_ROLE = "scout_app"
_WORM_TABLES = ("audit_events", "raw_manifests")


def upgrade() -> None:
    password = os.environ.get("SC_APP_ROLE_PASSWORD", "scout-app-dev-only")

    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{_ROLE}') THEN
                EXECUTE format(
                    'CREATE ROLE {_ROLE} LOGIN PASSWORD %L '
                    'NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION',
                    '{password}'
                );
            END IF;
        END
        $$;
        """
    )
    op.execute(
        f"""
        DO $$
        BEGIN
            EXECUTE format('GRANT CONNECT ON DATABASE %I TO {_ROLE}', current_database());
        END
        $$;
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {_ROLE};")
    op.execute(
        f"""
        DO $$
        DECLARE
            t text;
        BEGIN
            FOR t IN
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                  AND table_name <> 'alembic_version'
            LOOP
                IF t = ANY(ARRAY['{_WORM_TABLES[0]}', '{_WORM_TABLES[1]}']) THEN
                    EXECUTE format('GRANT SELECT, INSERT ON TABLE %I TO {_ROLE}', t);
                ELSE
                    EXECUTE format(
                        'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE %I TO {_ROLE}', t
                    );
                END IF;
            END LOOP;
        END
        $$;
        """
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {_ROLE};"
    )


def downgrade() -> None:
    op.execute(
        f"ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public "
        f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM {_ROLE};"
    )
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {_ROLE};")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {_ROLE};")
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{_ROLE}') THEN
                EXECUTE 'DROP ROLE {_ROLE}';
            END IF;
        END
        $$;
        """
    )
