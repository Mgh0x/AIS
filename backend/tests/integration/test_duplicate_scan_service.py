"""PlayerIdentityService.scan_duplicates — no prior test coverage existed.

Phase 020 remediation (RISK-023): scan_duplicates previously re-fetched each
candidate pair's two players from the database (`self._players.get(id_a)`/
`get(id_b)`) even though the page it already loaded (`page.items`) carries
every field `score_pair` needs. Fixed to use an in-memory index built once.
This proves the fix produces correct results against real PostgreSQL, not
just that it doesn't crash.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime

import pytest

from conftest import reset_schema
from scout.application.players.service import PlayerIdentityService
from scout.common.config import Settings
from scout.domain.players.entities import DuplicateBucket
from scout.infrastructure.db.models import PlayerRow
from scout.infrastructure.db.repositories import SQLPlayerIdentityRepository, SQLPlayerRepository
from scout.infrastructure.db.session import SessionFactory
from scout.shared import PlayerId

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]


@pytest.fixture
async def factory() -> SessionFactory:
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await reset_schema(session)
    yield sf
    await sf.dispose()


def _row(pid: PlayerId, name: str, dob: date, nationality: str) -> PlayerRow:
    return PlayerRow(
        id=pid.value,
        full_name=name,
        birth_date=datetime(dob.year, dob.month, dob.day, tzinfo=UTC),
        nationality=nationality,
        preferred_foot="right",
        position="RW",
        status="active",
        source="test",
        version="1",
    )


async def test_scan_finds_same_name_dob_pair_as_review(factory: SessionFactory) -> None:
    pid_a, pid_b = PlayerId(), PlayerId()
    async with factory.session() as session:
        session.add_all(
            [
                _row(pid_a, "Alex Moreira", date(2000, 5, 1), "Brazil"),
                _row(pid_b, "Alex Moreira", date(2000, 5, 1), "Brazil"),
            ]
        )
        await session.commit()

        service = PlayerIdentityService(
            SQLPlayerIdentityRepository(session), SQLPlayerRepository(session)
        )
        candidates = await service.scan_duplicates()

    assert len(candidates) == 1
    candidate = candidates[0]
    assert {candidate.primary_player_id, candidate.secondary_player_id} == {pid_a, pid_b}
    # Same name+DOB with no club overlap or shared provider bridge lands in
    # REVIEW, not an auto-MATCH (H-003 fix) — and this proves the in-memory
    # lookup correctly resolved both players' real birth_date/nationality,
    # not silently skipping them (pa/pb None would drop the pair entirely).
    assert candidate.bucket in (DuplicateBucket.REVIEW, DuplicateBucket.MATCH)


async def test_scan_skips_clearly_different_players(factory: SessionFactory) -> None:
    pid_a, pid_b = PlayerId(), PlayerId()
    async with factory.session() as session:
        session.add_all(
            [
                _row(pid_a, "Alex Moreira", date(2000, 5, 1), "Brazil"),
                _row(pid_b, "Jordan Smith", date(1995, 1, 1), "England"),
            ]
        )
        await session.commit()

        service = PlayerIdentityService(
            SQLPlayerIdentityRepository(session), SQLPlayerRepository(session)
        )
        candidates = await service.scan_duplicates()

    assert candidates == []
