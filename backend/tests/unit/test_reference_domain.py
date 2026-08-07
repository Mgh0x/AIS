"""Unit tests for FAZ 017 football reference domain entities."""

from __future__ import annotations

import uuid

import pytest

from scout.domain.reference.entities import (
    Country,
    Federation,
    FederationKind,
    Position,
    PositionLine,
    PositionSide,
    ProviderId,
    ProviderName,
    ReferenceEntityType,
    Season,
    Stage,
    StageKind,
    Venue,
)
from scout.shared import (
    CompetitionId,
    CountryId,
    FederationId,
    PositionId,
    SeasonId,
    StageId,
    VenueId,
)


class TestFederation:
    def test_valid_world_body(self):
        f = Federation(id=FederationId(), code="FIFA", name="FIFA", kind=FederationKind.WORLD)
        assert f.id is not None
        assert f.kind == FederationKind.WORLD
        assert f.parent_id is None
        assert f.source.source == "seed"

    def test_valid_confederation(self):
        parent = FederationId()
        f = Federation(
            id=FederationId(),
            code="UEFA",
            name="UEFA",
            kind=FederationKind.CONFEDERATION,
            parent_id=parent,
        )
        assert f.parent_id == parent

    def test_name_mandatory(self):
        with pytest.raises(ValueError, match="name is mandatory"):
            Federation(id=FederationId(), code="FIFA", name="", kind=FederationKind.WORLD)

    def test_code_must_be_uppercase(self):
        with pytest.raises(ValueError, match="1-8 uppercase"):
            Federation(id=FederationId(), code="fifa", name="FIFA", kind=FederationKind.WORLD)

    def test_code_too_long(self):
        with pytest.raises(ValueError, match="1-8 uppercase"):
            Federation(
                id=FederationId(),
                code="ABCDEFGHI",
                name="Too Long",
                kind=FederationKind.WORLD,
            )


class TestCountry:
    def test_valid_country(self):
        federation = FederationId()
        c = Country(id=CountryId(), code="ENG", name="England", federation_id=federation)
        assert c.code == "ENG"
        assert c.federation_id == federation

    def test_name_mandatory(self):
        with pytest.raises(ValueError, match="name is mandatory"):
            Country(id=CountryId(), code="ENG", name="")

    def test_code_must_be_three_uppercase(self):
        with pytest.raises(ValueError, match="3 uppercase"):
            Country(id=CountryId(), code="eng", name="England")

    def test_code_too_short(self):
        with pytest.raises(ValueError, match="3 uppercase"):
            Country(id=CountryId(), code="EN", name="England")

    def test_no_federation(self):
        c = Country(id=CountryId(), code="ENG", name="England")
        assert c.federation_id is None


class TestSeason:
    def test_valid_season(self):
        comp_id = CompetitionId()
        s = Season(
            id=SeasonId(),
            competition_id=comp_id,
            season_year=2025,
            name="Premier League 2025/26",
        )
        assert s.competition_id == comp_id
        assert s.season_year == 2025
        assert s.start_date is None

    def test_name_mandatory(self):
        with pytest.raises(ValueError, match="name is mandatory"):
            Season(id=SeasonId(), competition_id=CompetitionId(), season_year=2025, name="")

    def test_season_year_positive(self):
        with pytest.raises(ValueError, match="positive"):
            Season(id=SeasonId(), competition_id=CompetitionId(), season_year=0, name="Bad")

    def test_end_before_start_rejected(self):
        from datetime import date

        with pytest.raises(ValueError, match="start_date must not be after end_date"):
            Season(
                id=SeasonId(),
                competition_id=CompetitionId(),
                season_year=2025,
                name="Bad",
                start_date=date(2026, 1, 1),
                end_date=date(2025, 1, 1),
            )


class TestStage:
    def test_valid_stage(self):
        season_id = SeasonId()
        s = Stage(
            id=StageId(),
            season_id=season_id,
            name="League phase",
            kind=StageKind.LEAGUE,
            stage_order=0,
        )
        assert s.kind == StageKind.LEAGUE
        assert s.stage_order == 0

    def test_name_mandatory(self):
        with pytest.raises(ValueError, match="name is mandatory"):
            Stage(id=StageId(), season_id=SeasonId(), name="", kind=StageKind.LEAGUE, stage_order=0)

    def test_stage_order_non_negative(self):
        with pytest.raises(ValueError, match=">= 0"):
            Stage(
                id=StageId(),
                season_id=SeasonId(),
                name="Bad",
                kind=StageKind.LEAGUE,
                stage_order=-1,
            )


class TestVenue:
    def test_valid_venue(self):
        v = Venue(id=VenueId(), name="Wembley", city="London", capacity=90000)
        assert v.name == "Wembley"
        assert v.capacity == 90000
        assert v.is_neutral is False

    def test_neutral_venue(self):
        v = Venue(id=VenueId(), name="Lusail Stadium", is_neutral=True)
        assert v.is_neutral is True

    def test_name_mandatory(self):
        with pytest.raises(ValueError, match="name is mandatory"):
            Venue(id=VenueId(), name="")

    def test_capacity_positive(self):
        with pytest.raises(ValueError, match="positive"):
            Venue(id=VenueId(), name="Tiny", capacity=0)


class TestPosition:
    def test_valid_position(self):
        p = Position(
            id=PositionId(),
            code="RW",
            name="Right Winger",
            line=PositionLine.FORWARD,
            side=PositionSide.RIGHT,
        )
        assert p.code == "RW"
        assert p.line == PositionLine.FORWARD
        assert p.side == PositionSide.RIGHT

    def test_name_mandatory(self):
        with pytest.raises(ValueError, match="name is mandatory"):
            Position(
                id=PositionId(),
                code="GK",
                name="",
                line=PositionLine.GOALKEEPER,
                side=PositionSide.CENTER,
            )

    def test_code_too_short(self):
        with pytest.raises(ValueError, match="2-4 uppercase"):
            Position(
                id=PositionId(),
                code="G",
                name="Bad",
                line=PositionLine.GOALKEEPER,
                side=PositionSide.CENTER,
            )

    def test_code_too_long(self):
        with pytest.raises(ValueError, match="2-4 uppercase"):
            Position(
                id=PositionId(),
                code="GOALK",
                name="Bad",
                line=PositionLine.GOALKEEPER,
                side=PositionSide.CENTER,
            )

    def test_code_lowercase_rejected(self):
        with pytest.raises(ValueError, match="2-4 uppercase"):
            Position(
                id=PositionId(),
                code="rw",
                name="Right Winger",
                line=PositionLine.FORWARD,
                side=PositionSide.RIGHT,
            )


class TestProviderId:
    def test_valid_mapping(self):
        eid = uuid.uuid4()
        pid = ProviderId(
            entity_type=ReferenceEntityType.COMPETITION,
            entity_id=eid,
            provider=ProviderName.STATSBOMB,
            provider_key="2",
        )
        assert pid.entity_id == eid
        assert pid.provider == ProviderName.STATSBOMB

    def test_provider_key_mandatory(self):
        with pytest.raises(ValueError, match="provider_key is mandatory"):
            ProviderId(
                entity_type=ReferenceEntityType.COMPETITION,
                entity_id=uuid.uuid4(),
                provider=ProviderName.STATSBOMB,
                provider_key="",
            )
