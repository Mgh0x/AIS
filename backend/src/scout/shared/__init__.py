"""Shared building blocks: typed identifiers, errors, base values."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar


class Id:
    """Marker base for typed UUID wrappers."""

    __slots__ = ("value",)

    def __init__(self, value: uuid.UUID | str | None = None) -> None:
        if value is None:
            value = uuid.uuid4()
        self.value = value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.value})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, type(self)) and self.value == other.value

    def __hash__(self) -> int:
        return hash((type(self).__name__, self.value))


class PlayerId(Id):
    pass


class ClubId(Id):
    pass


class RoleId(Id):
    pass


class CompetitionId(Id):
    pass


class FederationId(Id):
    pass


class CountryId(Id):
    pass


class SeasonId(Id):
    pass


class StageId(Id):
    pass


class VenueId(Id):
    pass


class PositionId(Id):
    pass


class DecisionId(Id):
    pass


class AuditEventId(Id):
    pass


class TenantId(Id):
    pass


class AliasId(Id):
    pass


class ProviderMappingId(Id):
    pass


class MembershipId(Id):
    pass


class FieldConfidenceId(Id):
    pass


class IdentityResolutionId(Id):
    pass


class LicenseId(Id):
    pass


class ProviderId(Id):
    pass


class DatasetId(Id):
    pass


class LineageId(Id):
    pass


class MetricKey:
    """Typed, registered metric identifiers.

    A metric may not exist in the codebase until its definition is registered.
    This prevents 'invented metrics' — every key must map to a definition.
    """

    __slots__ = ("key",)

    _REGISTRY: ClassVar[set[str]] = set()

    def __init__(self, key: str) -> None:
        if not key:
            raise ValueError("metric key must be non-empty")
        if key not in type(self)._REGISTRY:
            raise ValueError(f"unknown metric key '{key}' — register it first")
        self.key = key

    @classmethod
    def register(cls, key: str) -> None:
        cls._REGISTRY.add(key)

    def __str__(self) -> str:
        return self.key

    def __repr__(self) -> str:
        return f"MetricKey({self.key})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, MetricKey) and self.key == other.key

    def __hash__(self) -> int:
        return hash(self.key)


class StrEnum_(StrEnum):  # noqa: N801 — trailing _ avoids shadowing enum.StrEnum
    """Base for str enums with a stable canonical value."""


class DomainError(Exception):
    """Base for all domain errors."""

    code = "DOMAIN_ERROR"


class IngestBlockedError(DomainError):
    """Raised by the provenance gate when a dataset may not be ingested.

    ``reasons`` lists every blocking condition in sequence order, so a
    consumer can explain exactly what must change before data may land
    (RISK-008: no provider adapter ships before the licensing ledger).
    """

    code = "INGEST_BLOCKED"

    def __init__(self, dataset: str, reasons: list[str]) -> None:
        self.dataset = dataset
        self.reasons = reasons
        super().__init__(f"ingest of dataset '{dataset}' is blocked: {'; '.join(reasons)}")


@dataclass(frozen=True, slots=True)
class SourceVersion:
    """Provenance stamp required on every persisted row."""

    source: str
    version: str

    def __post_init__(self) -> None:
        if not self.source or not self.version:
            raise ValueError("source and version are mandatory")


@dataclass(frozen=True, slots=True)
class Percentage:
    value: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"percentage out of range: {self.value}")

    def __float__(self) -> float:
        return self.value

    def __str__(self) -> str:
        return f"{self.value * 100:.1f}%"

    def __le__(self, other: object) -> bool:
        return isinstance(other, Percentage) and self.value <= other.value

    def __ge__(self, other: object) -> bool:
        return isinstance(other, Percentage) and self.value >= other.value

    def __lt__(self, other: object) -> bool:
        return isinstance(other, Percentage) and self.value < other.value

    def __gt__(self, other: object) -> bool:
        return isinstance(other, Percentage) and self.value > other.value
