"""Unit tests for FAZ 021 ingestion domain (state machine + capabilities)."""

from __future__ import annotations

import pytest

from scout.domain.ingestion import (
    AvailabilityStatus,
    CapabilityDeclaration,
    DataCapability,
    IngestionRun,
    IngestionState,
    assert_valid_transition,
)
from scout.domain.provenance import DataUsePurpose
from scout.shared import CompetitionId, DatasetId, SeasonId

_DATASET = DatasetId()
_OBJECT_KEY = "competitions.json"


def _run(state: IngestionState = IngestionState.DISCOVERED) -> IngestionRun:
    return IngestionRun(
        id="run-1",
        dataset_id=_DATASET,
        object_key=_OBJECT_KEY,
        state=state,
    )


def test_success_spine_transitions() -> None:
    spine = [
        IngestionState.DISCOVERED,
        IngestionState.FETCHED,
        IngestionState.VALIDATED,
        IngestionState.STORED,
        IngestionState.READY_FOR_NORMALIZATION,
    ]
    runner = _run(IngestionState.DISCOVERED)
    for target in spine[1:]:
        runner = runner.transition(target)
        assert runner.state is target
    assert runner.state.is_success is True


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (IngestionState.DISCOVERED, IngestionState.STORED),  # skipping phases
        (IngestionState.FETCHED, IngestionState.FETCHED),  # no self-stay
        (IngestionState.READY_FOR_NORMALIZATION, IngestionState.STORED),  # backwards
        (IngestionState.STORED, IngestionState.VALIDATED),  # backwards
    ],
)
def test_illegal_transitions_raise(current: IngestionState, target: IngestionState) -> None:
    with pytest.raises(ValueError, match="illegal ingestion state transition"):
        assert_valid_transition(current, target)


@pytest.mark.parametrize(
    "failure",
    [
        IngestionState.LICENSE_DENIED,
        IngestionState.FETCH_FAILED,
        IngestionState.VALIDATION_FAILED,
        IngestionState.CHECKSUM_FAILED,
        IngestionState.STORAGE_FAILED,
    ],
)
@pytest.mark.parametrize(
    "current",
    [
        IngestionState.DISCOVERED,
        IngestionState.FETCHED,
        IngestionState.VALIDATED,
        IngestionState.STORED,
        IngestionState.READY_FOR_NORMALIZATION,
    ],
)
def test_failure_anytime(current: IngestionState, failure: IngestionState) -> None:
    """A run can fail from any state; failure is always effectively terminal."""
    assert_valid_transition(current, failure)
    assert failure.is_terminal and not failure.is_success
    # a terminal state must not admit further (non-failure) movement
    with pytest.raises(ValueError):
        assert_valid_transition(failure, IngestionState.READY_FOR_NORMALIZATION)


def test_terminal_and_success_flags() -> None:
    assert IngestionState.DISCOVERED.is_terminal is False
    assert IngestionState.READY_FOR_NORMALIZATION.is_terminal is True
    assert IngestionState.READY_FOR_NORMALIZATION.is_success is True
    assert IngestionState.STORED.is_success is True
    assert IngestionState.LICENSE_DENIED.is_success is False
    assert IngestionState.VALIDATION_FAILED.is_success is False


def test_run_identity_and_key() -> None:
    run = _run()
    assert run.run_key == (str(_DATASET.value), _OBJECT_KEY)
    assert run.purpose is DataUsePurpose.INGEST


def test_run_transition_preserves_metadata() -> None:
    run = _run(IngestionState.FETCHED)
    run = run.transition(IngestionState.VALIDATED)
    assert run.object_key == _OBJECT_KEY
    assert run.dataset_id == _DATASET


def test_invalid_ingestion_run_state_guard() -> None:
    with pytest.raises(ValueError):
        assert_valid_transition(IngestionState.READY_FOR_NORMALIZATION, IngestionState.DISCOVERED)


def test_capability_zero_vs_unknown_distinct() -> None:
    """PROVIDED-with-NULL count, PROVIDED-zero and NOT_PROVIDED must not merge."""
    provided_unknown = CapabilityDeclaration(
        dataset_id=_DATASET,
        capability=DataCapability.SHOT_DATA,
        status=AvailabilityStatus.PROVIDED,
        count=None,
    )
    provided_zero = CapabilityDeclaration(
        dataset_id=_DATASET,
        capability=DataCapability.SHOT_DATA,
        status=AvailabilityStatus.PROVIDED,
        count=0,
    )
    not_provided = CapabilityDeclaration(
        dataset_id=_DATASET,
        capability=DataCapability.TRACKING_DATA,
        status=AvailabilityStatus.NOT_PROVIDED,
    )
    unresolved = CapabilityDeclaration(
        dataset_id=_DATASET,
        capability=DataCapability.SCOUT_REPORTS,
        status=AvailabilityStatus.UNKNOWN,
    )
    assert (provided_unknown.status, provided_unknown.count) == (
        AvailabilityStatus.PROVIDED,
        None,
    )
    assert (provided_zero.status, provided_zero.count) == (AvailabilityStatus.PROVIDED, 0)
    # None is never treated as zero: distinct statuses + distinct counts
    states = {provided_unknown, provided_zero, not_provided, unresolved}
    assert len(states) == 4


def test_capability_negative_count_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        CapabilityDeclaration(
            dataset_id=_DATASET,
            capability=DataCapability.EVENT_DATA,
            status=AvailabilityStatus.PROVIDED,
            count=-1,
        )


def test_capability_season_requires_competition() -> None:
    with pytest.raises(ValueError, match="season requires a competition"):
        CapabilityDeclaration(
            dataset_id=_DATASET,
            capability=DataCapability.EVENT_DATA,
            status=AvailabilityStatus.PROVIDED,
            season_id=SeasonId(),
        )


def test_capability_scope_with_competition_is_legal() -> None:
    declaration = CapabilityDeclaration(
        dataset_id=_DATASET,
        capability=DataCapability.EVENT_DATA,
        status=AvailabilityStatus.PROVIDED,
        count=380,
        competition_id=CompetitionId(),
        season_id=SeasonId(),
    )
    assert declaration.count == 380


def test_capability_vocab_stays_finite() -> None:
    known = set(DataCapability)
    assert DataCapability.TRACKING_DATA in known
    assert len(known) == 8
