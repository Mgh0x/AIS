"""Player identity repository — DB-gated integration tests (FAZ 018)."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from conftest import reset_schema
from scout.common.config import Settings
from scout.domain.players.entities import (
    AliasId,
    AliasKind,
    FieldConfidence,
    FieldConfidenceId,
    IdentityResolution,
    IdentityResolutionId,
    MembershipId,
    MembershipKind,
    PlayerAlias,
    PlayerMembership,
    ProviderIdentityMapping,
    ProviderMappingId,
    ResolutionDecision,
)
from scout.infrastructure.db.models import ClubRow, CompetitionRow, PlayerRow
from scout.infrastructure.db.repositories import SQLPlayerIdentityRepository
from scout.infrastructure.db.session import SessionFactory
from scout.shared import ClubId, PlayerId

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]


@staticmethod
def _pid() -> PlayerId:
    return PlayerId()


@staticmethod
def _cid() -> ClubId:
    return ClubId()


@pytest.fixture
async def factory() -> SessionFactory:
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await reset_schema(session)
    yield sf
    await sf.dispose()


@pytest.fixture
def repo(factory: SessionFactory) -> SQLPlayerIdentityRepository:
    async def _init():
        pass

    return


# ---------------------------------------------------------- seed helpers


async def _seed_player(session: AsyncSession, pid: PlayerId, name: str, dob: date) -> None:
    session.add(
        PlayerRow(
            id=pid.value,
            full_name=name,
            birth_date=datetime(dob.year, dob.month, dob.day, tzinfo=UTC),
            nationality="Portugal",
            preferred_foot="right",
            position="RW",
            status="active",
            source="test",
            version="1",
        )
    )
    await session.flush()


async def _seed_club(session: AsyncSession, cid: uuid.UUID, name: str) -> None:

    comp_id = uuid.uuid4()
    session.add(
        CompetitionRow(
            id=comp_id,
            name="Test League",
            country="England",
            tier=1,
            domain="club",
            source="test",
            version="1",
        )
    )
    await session.flush()
    session.add(
        ClubRow(
            id=cid,
            name=name,
            short_code=name[:6].upper(),
            country="England",
            competition_id=comp_id,
            tactical_system="4-3-3",
            source="test",
            version="1",
        )
    )
    await session.flush()


# --------------------------------------------------------------- tests


async def test_alias_roundtrip(factory: SessionFactory) -> None:
    pid = _pid()
    async with factory.session() as session:
        await _seed_player(session, pid, "Alex Moreira", date(2001, 6, 1))
        repo = SQLPlayerIdentityRepository(session)
        alias = PlayerAlias(
            id=AliasId(),
            player_id=pid,
            kind=AliasKind.NICKNAME,
            value="Lex",
            normalized="lex",
        )
        await repo.add_alias(alias)
        await session.commit()

    async with factory.session() as session:
        repo = SQLPlayerIdentityRepository(session)
        aliases = await repo.list_aliases(pid)
        assert len(aliases) == 1
        assert aliases[0].value == "Lex"
        assert aliases[0].kind == AliasKind.NICKNAME


async def test_provider_mapping_uniqueness(factory: SessionFactory) -> None:
    pid_a, pid_b = _pid(), _pid()
    async with factory.session() as session:
        await _seed_player(session, pid_a, "Player A", date(2001, 1, 1))
        await _seed_player(session, pid_b, "Player B", date(2002, 2, 2))
        repo = SQLPlayerIdentityRepository(session)

        m = ProviderIdentityMapping(
            id=ProviderMappingId(),
            player_id=pid_a,
            provider_key="transfermarkt:player",
            external_id="12345",
        )
        await repo.add_provider_mapping(m)
        await session.commit()

        conflict = await repo.find_conflicting_provider("transfermarkt:player", "12345")
        assert conflict is not None
        assert conflict == pid_a

        assert await repo.find_conflicting_provider("transfermarkt:player", "99999") is None


async def test_membership_roundtrip(factory: SessionFactory) -> None:
    pid = _pid()
    cid = uuid.uuid4()
    async with factory.session() as session:
        await _seed_player(session, pid, "Alex", date(2001, 6, 1))
        await _seed_club(session, cid, "Arsenal")
        repo = SQLPlayerIdentityRepository(session)
        m = PlayerMembership(
            id=MembershipId(),
            player_id=pid,
            club_id=ClubId(cid),
            start=date(2022, 7, 1),
            end=date(2025, 6, 30),
            kind=MembershipKind.CONTRACT,
        )
        await repo.add_membership(m)
        await session.commit()

    async with factory.session() as session:
        repo = SQLPlayerIdentityRepository(session)
        memberships = await repo.list_memberships(pid)
        assert len(memberships) == 1
        assert memberships[0].club_id == ClubId(cid)


async def test_field_confidence_upsert(factory: SessionFactory) -> None:
    pid = _pid()
    async with factory.session() as session:
        await _seed_player(session, pid, "Alex", date(2001, 6, 1))
        repo = SQLPlayerIdentityRepository(session)
        fc = FieldConfidence(
            id=FieldConfidenceId(),
            player_id=pid,
            field_name="birth_date",
            confidence=0.6,
            note="year only",
        )
        await repo.set_field_confidence(fc)
        await session.commit()

        # update
        fc2 = FieldConfidence(
            id=FieldConfidenceId(),
            player_id=pid,
            field_name="birth_date",
            confidence=0.95,
            note="confirmed",
        )
        await repo.set_field_confidence(fc2)
        await session.commit()

    async with factory.session() as session:
        repo = SQLPlayerIdentityRepository(session)
        confs = await repo.list_field_confidences(pid)
        assert len(confs) == 1
        assert confs[0].confidence == 0.95
        assert confs[0].note == "confirmed"


async def test_resolution_record(factory: SessionFactory) -> None:
    pid_a, pid_b = _pid(), _pid()
    async with factory.session() as session:
        await _seed_player(session, pid_a, "Alex", date(2001, 6, 1))
        await _seed_player(session, pid_b, "Same Alex", date(2001, 6, 1))
        repo = SQLPlayerIdentityRepository(session)
        res = IdentityResolution(
            id=IdentityResolutionId(),
            primary_player_id=pid_a,
            secondary_player_id=pid_b,
            decision=ResolutionDecision.MERGED,
            score=0.92,
            method="auto",
            actor="system",
            note="provider bridge agreement",
        )
        await repo.record_resolution(res)
        await session.commit()

    async with factory.session() as session:
        repo = SQLPlayerIdentityRepository(session)
        all_res = await repo.list_resolutions()
        assert len(all_res) == 1
        assert all_res[0].decision == ResolutionDecision.MERGED


async def test_merge_repoint_children_and_flag(factory: SessionFactory) -> None:
    primary, secondary = _pid(), _pid()
    async with factory.session() as session:
        await _seed_player(session, primary, "Primary", date(2001, 6, 1))
        await _seed_player(session, secondary, "Secondary", date(2001, 6, 1))
        repo = SQLPlayerIdentityRepository(session)

        alias = PlayerAlias(
            id=AliasId(),
            player_id=secondary,
            kind=AliasKind.NICKNAME,
            value="Sec",
            normalized="sec",
        )
        await repo.add_alias(alias)

        mapping = ProviderIdentityMapping(
            id=ProviderMappingId(),
            player_id=secondary,
            provider_key="transfermarkt:player",
            external_id="99999",
        )
        await repo.add_provider_mapping(mapping)
        await session.commit()

    async with factory.session() as session:
        repo = SQLPlayerIdentityRepository(session)
        await repo.repoint_children(secondary, primary)
        await repo.set_duplicate_of(secondary, primary)
        await session.commit()

    async with factory.session() as session:
        repo = SQLPlayerIdentityRepository(session)
        aliases = await repo.list_aliases(primary)
        assert len(aliases) == 1
        assert aliases[0].value == "Sec"
        assert aliases[0].player_id == primary

        mappings = await repo.list_provider_mappings(primary)
        assert len(mappings) == 1
        assert mappings[0].external_id == "99999"

        # secondary aliases should be empty (moved)
        secondary_aliases = await repo.list_aliases(secondary)
        assert len(secondary_aliases) == 0

        # secondary row marked
        from scout.infrastructure.db.models import PlayerRow

        row = await session.get(PlayerRow, secondary.value)
        assert row is not None
        assert row.duplicate_of == primary.value
