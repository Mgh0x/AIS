"""Player identity value objects and recorded resolution decisions (FAZ 018).

These are pure, infrastructure-free domain types. Scored duplicate candidates
and the resolution transcript live here; the scoring mathematics lives in
``identity.py`` so it can be unit-tested in isolation.

Reference: research R2026-015 (Reep register semantics, Fellegi–Sunter
weighted-field matching, FIFA Connect duplicate handling).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from scout.shared import (
    AliasId,
    ClubId,
    FieldConfidenceId,
    IdentityResolutionId,
    MembershipId,
    PlayerId,
    ProviderMappingId,
    StrEnum_,
)


class AliasKind(StrEnum_):
    """Why a name string is another face of the same person."""

    NICKNAME = "nickname"
    TRANSLITERATION = "transliteration"
    ALTERNATE_SPELLING = "alternate_spelling"
    INITIALS = "initials"


class MembershipKind(StrEnum_):
    CONTRACT = "contract"
    LOAN = "loan"
    YOUTH = "youth"


class DuplicateBucket(StrEnum_):
    """Classification of a scored pair: match (auto), review, or non-match."""

    MATCH = "match"
    REVIEW = "review"
    NON_MATCH = "non_match"


class ResolutionDecision(StrEnum_):
    MERGED = "merged"
    REJECTED = "rejected"


# Identity fields that can carry a per-field confidence value. Kept as a closed
# set so a typo'd field name can never be silently written (defense in depth on
# top of the API schema).
IDENTITY_FIELDS: tuple[str, ...] = (
    "full_name",
    "birth_date",
    "nationality",
    "preferred_foot",
    "position",
)


@dataclass(frozen=True, slots=True)
class PlayerAlias:
    """An alternate name under which a player is known."""

    id: AliasId
    player_id: PlayerId
    kind: AliasKind
    value: str
    normalized: str = ""

    def __post_init__(self) -> None:
        if not self.value.strip():
            raise ValueError("alias value is mandatory")


@dataclass(frozen=True, slots=True)
class ProviderIdentityMapping:
    """One provider bridge: exactly one (provider, namespace, external id).

    Mirror of Reep 'provider bridges as namespace-scoped IDs' (R2026-015): the
    bare external id is never a global join key; the triplet identifies a
    person face uniquely.
    """

    id: ProviderMappingId
    player_id: PlayerId
    provider_key: str
    external_id: str
    verified: bool = False
    verified_by: str | None = None

    def __post_init__(self) -> None:
        if not self.provider_key or ":" not in self.provider_key or not self.external_id:
            raise ValueError("provider_key must include a provider namespace")


@dataclass(frozen=True, slots=True)
class PlayerMembership:
    """A player's historical club membership — structural identity evidence.

    Career continuity across two rows (same club over an unbroken-ish span) is
    the strongest non-provider signal that two rows are one person (R2026-015).
    """

    id: MembershipId
    player_id: PlayerId
    club_id: ClubId
    start: date
    end: date | None = None
    kind: MembershipKind = MembershipKind.CONTRACT

    def __post_init__(self) -> None:
        if self.end is not None and self.end < self.start:
            raise ValueError("membership end precedes start")

    def overlaps(self, other: PlayerMembership) -> int:
        """Days of overlap between two memberships (structural similarity)."""
        lo = max(self.start, other.start)
        hi = min(self.end or date.max, other.end or date.max)
        if hi < lo:
            return 0
        return (hi - lo).days

    @property
    def is_current(self) -> bool:
        return self.end is None


@dataclass(frozen=True, slots=True)
class FieldConfidence:
    """How much the platform trusts one identity field of a player.

    Bound to [0, 1]; a low value (e.g. birth_date 0.4 when only a year is
    known) both guards downstream weighting and explains itself in evidence
    lists. It is the queryable meta-layer over the stored field's provenance.
    """

    id: FieldConfidenceId
    player_id: PlayerId
    field_name: str
    confidence: float
    note: str | None = None

    def __post_init__(self) -> None:
        if self.field_name not in IDENTITY_FIELDS:
            raise ValueError(f"unknown identity field '{self.field_name}'")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("field confidence out of [0, 1]")


@dataclass(frozen=True, slots=True)
class PairEvidence:
    """One scored comparison dimension between two player rows."""

    label: str
    value: float
    detail: str


@dataclass(frozen=True, slots=True)
class DuplicateCandidate:
    """A scored (primary, secondary) player pair awaiting resolution."""

    primary_player_id: PlayerId
    secondary_player_id: PlayerId
    score: float
    bucket: DuplicateBucket
    evidence: tuple[PairEvidence, ...] = ()
    method: str = "fields-match-v1"
    reasons: tuple[str, ...] = ()

    def describe(self) -> str:
        bits = " · ".join(f"{e.label}={e.value:.2f} ({e.detail})" for e in self.evidence)
        return f"score={self.score:.2f} bucket={self.bucket.value} [{bits}]"


@dataclass(frozen=True, slots=True)
class IdentityResolution:
    """A recorded duplicate-resolution decision (audit-able, never erased)."""

    id: IdentityResolutionId
    primary_player_id: PlayerId
    secondary_player_id: PlayerId
    decision: ResolutionDecision
    score: float
    method: str
    actor: str
    note: str | None = None

    def __post_init__(self) -> None:
        if self.primary_player_id == self.secondary_player_id:
            raise ValueError("primary and secondary player must differ")
