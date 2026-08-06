"""validate clubs.country against clubs.country_id's countries.name

Revision ID: 0014
Revises: 0013
Create Date: 2026-08-07

Phase 020 remediation (RISK-032): `clubs` carries both a free-text `country`
column (original) and a later `country_id` FK to `countries` (added when the
country reference table landed), with nothing tying the two together. They
could silently disagree — e.g. `country='England'` while `country_id` points
at Spain — since nothing has ever enforced that they describe the same place.

Verified against the actual data before writing this: every current seeded
club that sets `country_id` also sets `country` to the exact matching
`countries.name` (the codebase's real, if unenforced, convention). This
migration makes that convention a real, store-level guarantee: a BEFORE
INSERT/UPDATE trigger that, whenever `country_id` is set, requires `country`
to equal that row's `countries.name` exactly. `country_id IS NULL` (the
common case for as-yet-unmapped country text) is unaffected — this only
guards against disagreement once both are actually populated, the same
"validate, don't guess" approach already used for `provider_ids` (0012).

Deliberately not attempted here: backfilling `country_id` for existing rows
that only have free text (e.g. mapping "Spain" -> the Spain `countries` row
for every club missing `country_id`). That is a data-quality decision, not a
schema constraint, and isn't safe to automate without reviewing every
distinct free-text value against the country reference table for false
matches (e.g. ambiguous historical names). Left as a documented follow-up.
"""

from __future__ import annotations

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_GUARD_FN = "guard_club_country_consistency"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_GUARD_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            expected_name text;
        BEGIN
            IF NEW.country_id IS NULL THEN
                RETURN NEW;
            END IF;
            SELECT name INTO expected_name FROM countries WHERE id = NEW.country_id;
            IF expected_name IS NULL THEN
                RAISE EXCEPTION
                    'clubs.country_id % does not reference an existing country', NEW.country_id
                    USING ERRCODE = '23503';
            END IF;
            IF NEW.country IS DISTINCT FROM expected_name THEN
                RAISE EXCEPTION
                    'clubs.country (%) does not match countries.name (%) for country_id %',
                    NEW.country, expected_name, NEW.country_id
                    USING ERRCODE = '23514';  -- check_violation
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"CREATE TRIGGER trg_clubs_country_consistency "
        f"BEFORE INSERT OR UPDATE OF country, country_id ON clubs "
        f"FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}();"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_clubs_country_consistency ON clubs;")
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}();")
