"""Raw Data Ingestion domain (FAZ 021).

The ingestion boundary sits between a ``ProviderAdapterPort`` implementation
(``application/ingestion_ports.py``, frozen contract from FAZ 020.1) and the
existing provenance licensing gate / WORM manifest registry (FAZ 019). This
module defines the pure domain vocabulary that boundary works with:

- ``DataCapability`` — composable capability flags describing what kind of
  evidence a dataset can provide (event data, shot data, tracking data,
  video, ...). Together these flags are the "data tier" (A–E) description
  surface; tiers are *derived* from flags by later phases, never hardcoded
  to a league reputation.
- ``AvailabilityStatus`` — a four-way status for one capability/count pair.
  The distinction it exists to protect is **zero vs unknown**: a provider
  that publishes zero shots and a provider that does not publish shots at
  all must never collapse into the same number. ``count=None`` + a status
  that is not ``PROVIDED`` keeps "we do not know" distinct from "zero",
  which is exactly the guarantee later analytics phases need (a missing
  statistic is not a zero statistic).
- ``IngestionState`` + ``IngestionRun`` — the ingestion state machine. A
  failed run can never reach ``READY_FOR_NORMALIZATION``; failure is a
  recorded terminal state, never a silent gap.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from scout.domain.provenance import DataUsePurpose
from scout.shared import CompetitionId, DatasetId, SeasonId, SourceVersion, StrEnum_


class DataCapability(StrEnum_):
    """Composable evidence capability a dataset can provide.

    Intentionally coarse and provider-neutral: a dataset either provides
    basic match data, appearances, event data, shot data, tracking data,
    video, scout reports, or physical data. Compositions of these flags
    describe data tiers; the flags are never rank-ordered here.
    """

    BASIC_MATCH_DATA = "basic_match_data"
    PLAYER_APPEARANCES = "player_appearances"
    EVENT_DATA = "event_data"
    SHOT_DATA = "shot_data"
    TRACKING_DATA = "tracking_data"
    VIDEO = "video"
    SCOUT_REPORTS = "scout_reports"
    PHYSICAL_DATA = "physical_data"


class AvailabilityStatus(StrEnum_):
    """Four-way availability truth for a capability/count pair.

    ``PROVIDED``      — the dataset supplies this capability; ``count`` (if
                       non-None) is the number of items covered.
    ``NOT_PROVIDED``  — the dataset does not carry this capability at all.
    ``UNKNOWN``       — we cannot tell yet (source undocumented, query
                       failed, coverage unmeasured). Never coerced to zero.
    ``NOT_APPLICABLE`` — the scope (e.g. a competition with no such concept)
                       does not admit the capability.
    """

    PROVIDED = "provided"
    NOT_PROVIDED = "not_provided"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class IngestionState(StrEnum_):
    """States of one raw-artifact ingestion run (FAZ 021).

    Success path: DISCOVERED → FETCHED → VALIDATED → STORED →
    READY_FOR_NORMALIZATION. Every failure is a distinct terminal state, so
    a run that was never stored can never be mistaken for a ready one.
    """

    DISCOVERED = "discovered"
    FETCHED = "fetched"
    VALIDATED = "validated"
    STORED = "stored"
    READY_FOR_NORMALIZATION = "ready_for_normalization"

    LICENSE_DENIED = "license_denied"
    FETCH_FAILED = "fetch_failed"
    VALIDATION_FAILED = "validation_failed"
    CHECKSUM_FAILED = "checksum_failed"
    STORAGE_FAILED = "storage_failed"

    @property
    def is_terminal(self) -> bool:
        return self in (
            IngestionState.STORED,
            IngestionState.READY_FOR_NORMALIZATION,
            IngestionState.LICENSE_DENIED,
            IngestionState.FETCH_FAILED,
            IngestionState.VALIDATION_FAILED,
            IngestionState.CHECKSUM_FAILED,
            IngestionState.STORAGE_FAILED,
        )

    @property
    def is_success(self) -> bool:
        return self in (
            IngestionState.STORED,
            IngestionState.READY_FOR_NORMALIZATION,
        )

    @property
    def is_failure(self) -> bool:
        return self.is_terminal and not self.is_success


# Allowed forward transitions of the state machine, keyed by (from, to).
# The empty key maps every from-state to the failure terminals, so a run can
# fail from anywhere but can only advance along the success spine.
_SUCCESS_SPINE: dict[IngestionState, IngestionState] = {
    IngestionState.DISCOVERED: IngestionState.FETCHED,
    IngestionState.FETCHED: IngestionState.VALIDATED,
    IngestionState.VALIDATED: IngestionState.STORED,
    IngestionState.STORED: IngestionState.READY_FOR_NORMALIZATION,
}
_FAILURE_TERMINALS = (
    IngestionState.LICENSE_DENIED,
    IngestionState.FETCH_FAILED,
    IngestionState.VALIDATION_FAILED,
    IngestionState.CHECKSUM_FAILED,
    IngestionState.STORAGE_FAILED,
)


def assert_valid_transition(current: IngestionState, target: IngestionState) -> None:
    """Raise if ``current -> target`` is not a legal state-machine move."""
    if target in _FAILURE_TERMINALS:
        return
    if _SUCCESS_SPINE.get(current) is target:
        return
    raise ValueError(f"illegal ingestion state transition: {current.value} -> {target.value}")


@dataclass(frozen=True, slots=True)
class CapabilityDeclaration:
    """One capability/coverage fact for a dataset scope.

    ``count`` is the number of covered items (matches, players, reports)
    where the source is actually known. ``count=None`` combined with a
    status other than ``PROVIDED`` means "unknown", never "zero" — the
    zero-vs-unknown rule (FAZ 021) is enforced at this dataclass boundary:
    ``PROVIDED`` with ``count=None`` is legal (available, coverage not yet
    counted) and remains distinguishable from ``NOT_PROVIDED``.

    ``competition_id``/``season_id`` narrow the scope; both None means the
    declaration covers the dataset globally (e.g. its reference files).
    """

    dataset_id: DatasetId
    capability: DataCapability
    status: AvailabilityStatus
    count: int | None = None
    competition_id: CompetitionId | None = None
    season_id: SeasonId | None = None
    notes: str = ""
    source: SourceVersion | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.count is not None and self.count < 0:
            raise ValueError("capability count must be non-negative")
        if self.season_id is not None and self.competition_id is None:
            raise ValueError("season requires a competition scope")


@dataclass(frozen=True, slots=True)
class IngestionRun:
    """One recorded attempt to land one raw artifact (FAZ 021).

    ``run_key`` is the idempotency identity: the same (dataset_id,
    object_key) is the same logical artifact; re-ingesting with unchanged
    bytes is a no-op, re-ingesting changed bytes creates a *new version*
    under a versioned object key (ADR-021 rule 2: provider version is part
    of identity, never an overwrite).
    """

    id: str
    dataset_id: DatasetId
    object_key: str
    state: IngestionState = IngestionState.DISCOVERED
    purpose: DataUsePurpose = DataUsePurpose.INGEST
    content_sha256: str | None = None
    byte_size: int | None = None
    media_type: str | None = None
    provider_version: str | None = None
    resource_ref: str = ""
    error_message: str | None = None
    warning: str | None = None
    note: str | None = None
    acquired_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    source: SourceVersion | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def run_key(self) -> tuple[str, str]:
        return (str(self.dataset_id.value), self.object_key)

    def transition(
        self, target: IngestionState, *, error_message: str | None = None
    ) -> IngestionRun:
        """Return a copy in ``target`` state, enforcing the machine's rules."""
        assert_valid_transition(self.state, target)
        return IngestionRun(
            id=self.id,
            dataset_id=self.dataset_id,
            object_key=self.object_key,
            state=target,
            purpose=self.purpose,
            content_sha256=self.content_sha256,
            byte_size=self.byte_size,
            media_type=self.media_type,
            provider_version=self.provider_version,
            resource_ref=self.resource_ref,
            error_message=error_message,
            warning=self.warning,
            note=self.note,
            acquired_at=self.acquired_at,
            source=self.source,
            created_at=self.created_at,
            updated_at=datetime.now(UTC),
        )
