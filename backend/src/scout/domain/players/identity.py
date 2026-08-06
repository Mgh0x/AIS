"""Player identity matching — pure, versioned, dependency-free (FAZ 018).

Design (research R2026-015):

- Fellegi–Sunter-style *weighted field comparison*: each dimension yields a
  [0, 1] comparison value; the pair score is a weighted sum with explicit,
  versioned weights (``METHOD_VERSION``). No probabilistic parameter fitting
  yet — the corpus is tiny and unsupervised EM on seed data would be noise;
  thresholds and golden-pair tuning land with the dataset phases (FAZ 21–30)
  where real provider volume arrives.
- *Structure over text*: name + DOB agreement alone is **never** proof
  (Reep: real people share both; a provider can file the wrong name under the
  right career). Auto-merge requires structural evidence: an unbroken-ish club
  membership span across both rows, or a shared provider bridge.
- *Independent-agreement rule* (ADR-004 family): a shared provider bridge
  between two rows is definitive (same face of the person seen by one
  provider) and lifts a pair straight to MATCH.
- *Deterministic guard*: identical normalized name AND identical DOB with no
  structural evidence -> REVIEW, never auto-merge. Human decides.
- *Blocking*: pairs are only compared when they share at least one normalized
  name token (or the corpus is small), keeping the O(n^2) candidate space
  bounded without a phonetic index.

Everything here is a pure function of the inputs — unit-testable without I/O.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Sequence
from datetime import date

from scout.domain.players.entities import (
    DuplicateBucket,
    DuplicateCandidate,
    PairEvidence,
    PlayerMembership,
)
from scout.shared import PlayerId

METHOD_VERSION = "fields-match-v1"

# Versioned field weights (sum = 1.0). Bump METHOD_VERSION whenever these change
# so recorded scores stay comparable to the method that produced them.
WEIGHTS: dict[str, float] = {
    "name": 0.40,
    "birth_date": 0.30,
    "nationality": 0.10,
    "membership": 0.20,
}

AUTO_MATCH_THRESHOLD = 0.80
REVIEW_THRESHOLD = 0.60
NO_SIGNAL_SCORE = 0.50
TOKEN_ORDER_SCORE = 0.95
CONTAINS_SCORE = 0.80
DOB_MONTH_SCORE = 0.90
DOB_ADJACENT_YEAR_SCORE = 0.85
DOB_YEAR_SCORE = 0.60
DAYS_PER_YEAR = 365.0
SCORE_DECIMAL_PLACES = 4

# Blocking: only pair players sharing at least one normalized token, unless the
# corpus is small enough that exhaustive comparison is cheaper than index noise.
EXHAUSTIVE_LIMIT = 200


# ---------------------------------------------------------------- normalize


def normalize_name(name: str) -> str:
    """Lowercase, strip diacritics, keep alphanumerics, collapse spaces.

    The canonical comparison key for names and aliases; tokens are also the
    blocking keys. "Éder dos Santos" -> "eder dos santos".
    """
    folded = unicodedata.normalize("NFKD", name).casefold()
    ascii_only = "".join(c for c in folded if not unicodedata.combining(c))
    words = ("".join(c for c in part if c.isalnum()) for part in ascii_only.split())
    return " ".join(w for w in words if w)


def name_tokens(name: str) -> tuple[str, ...]:
    return tuple(normalize_name(name).split())


# ------------------------------------------------------------- comparators


def compare_names(a: str, b: str) -> tuple[float, str]:
    """Name similarity in [0, 1] with a human-readable detail string.

    Levels: exact -> 1.0; token-set-equal (order-insensitive) -> 0.95; one
    normalized name is a prefix/contains of the other -> 0.80; Jaro-style
    sequence ratio otherwise; empty vs empty -> 0.5 (no signal).
    """
    na, nb = normalize_name(a), normalize_name(b)
    if not na and not nb:
        return NO_SIGNAL_SCORE, "both names missing"
    if na == nb:
        return 1.0, "exact"
    ta, tb = set(na.split()), set(nb.split())
    if ta and ta == tb:
        return TOKEN_ORDER_SCORE, "same tokens, different order"
    if ta and (ta <= tb or tb <= ta):
        return CONTAINS_SCORE, "one name contains the other"
    ratio = _jaro_ratio(na, nb)
    return ratio, f"fuzzy {ratio:.2f}"


def compare_birth_dates(a: date | None, b: date | None) -> tuple[float, str]:
    """DOB similarity in [0, 1]; None signals no data (neutral 0.5)."""
    if a is None or b is None:
        return NO_SIGNAL_SCORE, "birth date missing on one side"
    if a == b:
        return 1.0, "exact"
    if a.year == b.year and a.month == b.month:
        return DOB_MONTH_SCORE, "day differs, month/year equal"
    if a.day == b.day and a.month == b.month and abs(a.year - b.year) == 1:
        return DOB_ADJACENT_YEAR_SCORE, "adjacent-year same day/month"
    if a.year == b.year:
        return DOB_YEAR_SCORE, "year only agrees"
    return 0.0, f"{a} vs {b}"


def compare_nationality(a: str | None, b: str | None) -> tuple[float, str]:
    if not a or not b:
        return NO_SIGNAL_SCORE, "nationality missing"
    if a.casefold() == b.casefold():
        return 1.0, "same"
    return 0.0, f"{a} vs {b}"


def membership_overlap(
    a: Sequence[PlayerMembership], b: Sequence[PlayerMembership]
) -> tuple[float, str]:
    """Career-continuity similarity in [0, 1].

    Structural evidence (Reep): two rows sharing a club over overlapping time
    are strong evidence of one person even when the name has drifted.
    Computed as a Jaccard-ish score over (club, overlapping-days) union.
    """
    if not a or not b:
        return 0.0, "no memberships"
    shared = 0.0
    touched: set[tuple[object, int]] = set()
    union = set()
    for ma in a:
        for mb in b:
            days = ma.overlaps(mb)
            if ma.club_id == mb.club_id and days > 0:
                key = (ma.club_id, ma.start.year)
                if key not in touched:
                    shared += min(days / DAYS_PER_YEAR, 1.0)
                    touched.add(key)
                union.add((mb.club_id, mb.start.year))
        union.add((ma.club_id, ma.start.year))
    union |= {(x.club_id, x.start.year) for x in b}
    if not union:
        return 0.0, "no memberships"
    return min(shared / float(len(union)), 1.0), f"shared {len(touched)} club-year(s)"


def _jaro_ratio(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


# ---------------------------------------------------------------- pipeline


def score_pair(
    *,
    primary_player_id: PlayerId,
    secondary_player_id: PlayerId,
    name_a: str,
    name_b: str,
    birth_a: date | None,
    birth_b: date | None,
    nationality_a: str | None,
    nationality_b: str | None,
    memberships_a: Sequence[PlayerMembership],
    memberships_b: Sequence[PlayerMembership],
    shared_provider_bridge: bool = False,
) -> DuplicateCandidate:
    """Score one (primary, secondary) pair into a DuplicateCandidate."""
    name_score, name_detail = compare_names(name_a, name_b)
    dob_score, dob_detail = compare_birth_dates(birth_a, birth_b)
    nat_score, nat_detail = compare_nationality(nationality_a, nationality_b)
    mem_score, mem_detail = membership_overlap(memberships_a, memberships_b)

    evidence = (
        PairEvidence("name", name_score, name_detail),
        PairEvidence("birth_date", dob_score, dob_detail),
        PairEvidence("nationality", nat_score, nat_detail),
        PairEvidence("membership", mem_score, mem_detail),
    )
    score = sum(WEIGHTS[label] * ev.value for ev, label in zip(evidence, WEIGHTS, strict=True))

    reasons: list[str] = []
    if shared_provider_bridge:
        score = 1.0
        reasons.append("shared provider bridge")
    if name_score >= TOKEN_ORDER_SCORE and dob_score >= DOB_MONTH_SCORE:
        reasons.append("same name and same birth date")

    bucket = _classify(score, name_score, dob_score, mem_score, shared_provider_bridge)
    return DuplicateCandidate(
        primary_player_id=primary_player_id,
        secondary_player_id=secondary_player_id,
        score=round(score, SCORE_DECIMAL_PLACES),
        bucket=bucket,
        evidence=evidence,
        method=METHOD_VERSION,
        reasons=tuple(reasons),
    )


def _classify(
    score: float,
    name_score: float,
    dob_score: float,
    mem_score: float,
    shared_provider_bridge: bool,
) -> DuplicateBucket:
    if shared_provider_bridge:
        return DuplicateBucket.MATCH
    same_identity = name_score >= TOKEN_ORDER_SCORE and dob_score >= DOB_MONTH_SCORE
    # Shared club membership is not identity proof: legitimate teammates
    # routinely overlap. Only an independent provider bridge auto-matches.
    structural = False
    if same_identity and not structural:
        # Deterministic guard: never auto-merge on name+DOB alone (R2026-015).
        return DuplicateBucket.REVIEW
    if score >= AUTO_MATCH_THRESHOLD and structural:
        return DuplicateBucket.MATCH
    if score >= REVIEW_THRESHOLD:
        return DuplicateBucket.REVIEW
    return DuplicateBucket.NON_MATCH


def blocked_pairs(
    players: Sequence[tuple[PlayerId, str]],
    *,
    exhaustive_limit: int = EXHAUSTIVE_LIMIT,
) -> Iterable[tuple[PlayerId, PlayerId, str, str]]:
    """Yield (id_a, id_b, name_a, name_b) candidate pairs.

    Blocking rule: same normalized name token, or the whole corpus if it is
    small (<= ``exhaustive_limit`` rows). Yields each unordered pair once.
    """
    if len(players) <= exhaustive_limit:
        for i in range(len(players)):
            for j in range(i + 1, len(players)):
                id_a, name_a = players[i]
                id_b, name_b = players[j]
                if id_a != id_b:
                    yield id_a, id_b, name_a, name_b
        return

    by_token: dict[str, list[tuple[PlayerId, str]]] = {}
    for pid, name in players:
        tokens = name_tokens(name) or ("",)
        for token in tokens:
            by_token.setdefault(token, []).append((pid, name))

    seen: set[tuple[PlayerId, PlayerId]] = set()
    for bucket in by_token.values():
        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                id_a, name_a = bucket[i]
                id_b, name_b = bucket[j]
                key = (id_a, id_b) if id_a.value < id_b.value else (id_b, id_a)
                if key not in seen:
                    seen.add(key)
                    yield id_a, id_b, name_a, name_b
