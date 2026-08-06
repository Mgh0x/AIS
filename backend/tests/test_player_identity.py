"""Player identity matching — pure unit tests (FAZ 018)."""

from __future__ import annotations

from datetime import date

from scout.domain.players.entities import (
    DuplicateBucket,
    MembershipId,
    MembershipKind,
    PlayerMembership,
)
from scout.domain.players.identity import (
    blocked_pairs,
    compare_birth_dates,
    compare_names,
    compare_nationality,
    membership_overlap,
    normalize_name,
    score_pair,
)
from scout.shared import ClubId, PlayerId


class TestNormalizeName:
    def test_lowercase_and_strip(self) -> None:
        assert normalize_name("  Éder dos Santos  ").casefold() == "eder dos santos"

    def test_diacritics_removed(self) -> None:
        assert normalize_name("João Félix").casefold() == "joao felix"

    def test_punctuation_stripped(self) -> None:
        assert normalize_name("O'Reilly, Jr.").casefold() == "oreilly jr"

    def test_empty(self) -> None:
        assert normalize_name("!@#") == ""


class TestCompareNames:
    def test_exact(self) -> None:
        score, detail = compare_names("Alex Moreira", "Alex Moreira")
        assert score == 1.0
        assert "exact" in detail

    def test_fuzzy(self) -> None:
        score, _ = compare_names("Alex Moreira", "Alex Morera")
        assert 0.5 < score < 1.0

    def test_one_contains_other(self) -> None:
        score, _ = compare_names("Alex Moreira dos Santos", "Alex Moreira")
        assert score == 0.80

    def test_tokens_different_order(self) -> None:
        score, _ = compare_names("Moreira Alex", "Alex Moreira")
        assert score == 0.95

    def test_both_empty(self) -> None:
        score, _ = compare_names("", "")
        assert score == 0.5

    def test_different_names(self) -> None:
        score, _ = compare_names("Alex", "Bruno")
        assert score < 0.5


class TestCompareBirthDates:
    def test_exact(self) -> None:
        d = date(2001, 6, 1)
        score, detail = compare_birth_dates(d, d)
        assert score == 1.0
        assert "exact" in detail

    def test_year_only_agrees(self) -> None:
        score, _ = compare_birth_dates(date(2001, 3, 15), date(2001, 9, 20))
        assert score == 0.60

    def test_differs(self) -> None:
        score, _ = compare_birth_dates(date(2001, 6, 1), date(1995, 6, 1))
        assert score == 0.0

    def test_one_none(self) -> None:
        score, _ = compare_birth_dates(date(2001, 6, 1), None)
        assert score == 0.5

    def test_both_none(self) -> None:
        score, _ = compare_birth_dates(None, None)
        assert score == 0.5


class TestCompareNationality:
    def test_same(self) -> None:
        score, _ = compare_nationality("Portugal", "Portugal")
        assert score == 1.0

    def test_different(self) -> None:
        score, _ = compare_nationality("Portugal", "Brazil")
        assert score == 0.0

    def test_missing(self) -> None:
        score, _ = compare_nationality("", "")
        assert score == 0.5


def _membership(pid: PlayerId, club: str, start: date, end: date | None = None) -> PlayerMembership:
    return PlayerMembership(
        id=MembershipId(),
        player_id=pid,
        club_id=ClubId(club),
        start=start,
        end=end,
        kind=MembershipKind.CONTRACT,
    )


class TestMembershipOverlap:
    def test_no_memberships(self) -> None:
        score, _ = membership_overlap([], [])
        assert score == 0.0

    def test_same_club_overlapping(self) -> None:
        a = _membership(
            PlayerId(), "aaaaaaaa-1111-4111-8111-111111111111", date(2022, 7, 1), date(2025, 6, 30)
        )
        b = _membership(
            PlayerId(), "aaaaaaaa-1111-4111-8111-111111111111", date(2024, 7, 1), date(2027, 6, 30)
        )
        score, _ = membership_overlap([a], [b])
        assert score > 0.0

    def test_different_clubs(self) -> None:
        a = _membership(PlayerId(), "aaaaaaaa-1111-4111-8111-111111111111", date(2022, 7, 1))
        b = _membership(PlayerId(), "bbbbbbbb-2222-4222-8222-222222222222", date(2022, 7, 1))
        score, _ = membership_overlap([a], [b])
        assert score == 0.0


class TestScorePair:
    def _player_id(self) -> PlayerId:
        return PlayerId()

    def test_exact_match_with_shared_club_requires_review(self) -> None:
        pid_a, pid_b = self._player_id(), self._player_id()
        a = _membership(
            pid_a, "aaaaaaaa-1111-4111-8111-111111111111", date(2022, 7, 1), date(2025, 6, 30)
        )
        b = _membership(
            pid_b, "aaaaaaaa-1111-4111-8111-111111111111", date(2024, 7, 1), date(2027, 6, 30)
        )
        c = score_pair(
            primary_player_id=pid_a,
            secondary_player_id=pid_b,
            name_a="Alex Moreira",
            name_b="Alex Moreira",
            birth_a=date(2001, 6, 1),
            birth_b=date(2001, 6, 1),
            nationality_a="Portugal",
            nationality_b="Portugal",
            memberships_a=[a],
            memberships_b=[b],
        )
        assert c.bucket == DuplicateBucket.REVIEW
        assert c.score > 0.8

    def test_name_dob_review_guard(self) -> None:
        pid_a, pid_b = self._player_id(), self._player_id()
        c = score_pair(
            primary_player_id=pid_a,
            secondary_player_id=pid_b,
            name_a="Alex Moreira",
            name_b="Alex Moreira",
            birth_a=date(2001, 6, 1),
            birth_b=date(2001, 6, 1),
            nationality_a="Portugal",
            nationality_b="Portugal",
            memberships_a=[],
            memberships_b=[],
        )
        # name+DOB identical but no structural → REVIEW guard
        assert c.bucket == DuplicateBucket.REVIEW

    def test_partial_low_score_non_match(self) -> None:
        pid_a, pid_b = self._player_id(), self._player_id()
        c = score_pair(
            primary_player_id=pid_a,
            secondary_player_id=pid_b,
            name_a="Alex Moreira",
            name_b="Alex Moreira",
            birth_a=date(2001, 6, 1),
            birth_b=date(1995, 8, 20),
            nationality_a="Portugal",
            nationality_b="Brazil",
            memberships_a=[],
            memberships_b=[],
        )
        assert c.bucket == DuplicateBucket.NON_MATCH

    def test_shared_provider_bridge_auto(self) -> None:
        pid_a, pid_b = self._player_id(), self._player_id()
        c = score_pair(
            primary_player_id=pid_a,
            secondary_player_id=pid_b,
            name_a="Alex M.",
            name_b="Alex Moreira",
            birth_a=date(2001, 6, 1),
            birth_b=date(2001, 6, 1),
            nationality_a="Portugal",
            nationality_b="Portugal",
            memberships_a=[],
            memberships_b=[],
            shared_provider_bridge=True,
        )
        assert c.bucket == DuplicateBucket.MATCH
        assert c.score == 1.0

    def test_different_person_non_match(self) -> None:
        pid_a, pid_b = self._player_id(), self._player_id()
        c = score_pair(
            primary_player_id=pid_a,
            secondary_player_id=pid_b,
            name_a="Alex Moreira",
            name_b="Bruno Cedric",
            birth_a=date(2001, 6, 1),
            birth_b=date(1999, 3, 10),
            nationality_a="Portugal",
            nationality_b="Portugal",
            memberships_a=[],
            memberships_b=[],
        )
        assert c.bucket == DuplicateBucket.NON_MATCH


class TestBlockedPairs:
    def test_small_exhaustive(self) -> None:
        a, b, c = PlayerId(), PlayerId(), PlayerId()
        players = [(a, "Alex"), (b, "Bruno"), (c, "Carlos")]
        pairs = list(blocked_pairs(players))
        assert len(pairs) == 3

    def test_blocking_skips_different_tokens(self) -> None:
        a, b = PlayerId(), PlayerId()
        players = [(a, "Alex Moreira"), (b, "Bruno Cedric")]
        pairs = list(blocked_pairs(players, exhaustive_limit=1))
        assert len(pairs) == 0

    def test_blocking_shared_token(self) -> None:
        a, b = PlayerId(), PlayerId()
        players = [(a, "Alex Moreira"), (b, "Alex Santos")]
        pairs = list(blocked_pairs(players, exhaustive_limit=1))
        assert len(pairs) == 1
