"""clubs.country vs clubs.country_id consistency (FAZ 020, RISK-032).

`ClubRow` carries both a free-text `country` column and a `country_id` FK to
`countries`, with nothing tying the two together before migration 0014 — a
club could have `country='England'` while `country_id` pointed at Spain.
Verifies the new trigger: mismatches are rejected, NULL `country_id` (the
common case for clubs without a mapped country yet) is unaffected, and a
correct match is accepted.
"""

from __future__ import annotations

import os
import uuid

import asyncpg
import pytest

pytestmark = pytest.mark.integration

_OWNER_URL = os.environ.get("SC_TEST_DATABASE_URL")
_MIGRATION_URL = os.environ.get("SC_MIGRATION_DATABASE_URL") or _OWNER_URL

if not _OWNER_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]


def _dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


@pytest.fixture
async def a_country() -> tuple[str, str]:
    """Returns (country_id, country_name) for a freshly inserted country row.

    DB-gated fixtures don't call seed() by default, so a real country row
    must be created here rather than assumed to already exist.
    """
    conn = await asyncpg.connect(_dsn(_MIGRATION_URL or _OWNER_URL or ""))
    country_id = uuid.uuid4()
    name = f"Testland {country_id.hex[:6]}"
    try:
        await conn.execute(
            "INSERT INTO countries (id, code, name, source, version) "
            "VALUES ($1, $2, $3, 'test', '1')",
            country_id,
            country_id.hex[:3].upper(),
            name,
        )
        yield str(country_id), name
    finally:
        await conn.execute("DELETE FROM clubs WHERE country_id = $1", country_id)
        await conn.execute("DELETE FROM countries WHERE id = $1", country_id)
        await conn.close()


async def _insert_club(country: str, country_id: str | None) -> None:
    conn = await asyncpg.connect(_dsn(_MIGRATION_URL or _OWNER_URL or ""))
    try:
        await conn.execute(
            "INSERT INTO clubs (id, name, short_code, country, tactical_system, "
            "country_id, source, version) VALUES ($1, $2, $3, $4, '4-4-2', $5, 'test', '1')",
            uuid.uuid4(),
            f"Consistency Test {uuid.uuid4().hex[:6]}",
            uuid.uuid4().hex[:6].upper(),
            country,
            uuid.UUID(country_id) if country_id else None,
        )
    finally:
        await conn.close()


async def test_matching_country_and_country_id_is_accepted(a_country: tuple[str, str]) -> None:
    country_id, name = a_country
    await _insert_club(name, country_id)


async def test_mismatched_country_text_is_rejected(a_country: tuple[str, str]) -> None:
    country_id, _name = a_country
    with pytest.raises(asyncpg.CheckViolationError):
        await _insert_club("Definitely Not The Right Country", country_id)


async def test_null_country_id_is_unaffected(a_country: tuple[str, str]) -> None:
    _country_id, _name = a_country
    await _insert_club("Any Free Text Country", None)
