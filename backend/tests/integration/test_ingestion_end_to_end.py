"""FAZ 021 end-to-end: local mirror adapter through the real gate + WORM.

This is the ROADMAP row-21 acceptance proof: one raw payload from a named,
license-checked open data source (StatsBomb Open Data, already registered
and verified in the seed) is fetched by a concrete ``ProviderAdapterPort``
implementation (``LocalArtifactAdapter`` reading a read-only local mirror),
flows through ``ProvenanceService.assert_ingest_allowed`` and lands in the
WORM ``raw_manifests`` table via ``register_raw_manifest`` with a real,
recomputed-by-the-service SHA-256 — not a stub.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from conftest import reset_schema
from scout.application.ingestion import _MAX_RAW_ARTIFACT_BYTES, IngestionService
from scout.application.provenance import ProvenanceService
from scout.common.config import Settings
from scout.domain.ingestion import (
    AvailabilityStatus,
    CapabilityDeclaration,
    DataCapability,
    IngestionState,
)
from scout.infrastructure.db.repositories import SQLProvenanceRepository
from scout.infrastructure.db.repositories.ingestion import SQLIngestionRepository
from scout.infrastructure.db.seed import seed
from scout.infrastructure.db.session import SessionFactory
from scout.infrastructure.ingestion.adapters.local import LocalArtifactAdapter
from scout.infrastructure.ingestion.storage import LocalFileRawArtifactStore
from scout.shared import DatasetId

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]

_OBJECT_KEY = "competitions.json"
_MEDIA_TYPE = "application/json"
_PROVIDER_VERSION = "0.0.1"
_BYTES = b'{"name": "competitions", "count": 400}'


@pytest.fixture
async def env(tmp_path: Path) -> dict[str, object]:
    """Schema + seed + fully-real service wiring on tmp mirror/store dirs.

    One session lives for the whole test (fixture lifetime), so the repos
    captured below stay usable and per-test isolation comes from
    ``reset_schema`` running on every fixture invocation.
    """
    settings = Settings(_env_file=None, database_url=_TEST_DB_URL)
    sf = SessionFactory(settings)

    mirror = tmp_path / "mirror"
    mirror.mkdir()
    (mirror / _OBJECT_KEY).write_bytes(_BYTES)

    store_root = tmp_path / "store"
    store_root.mkdir()

    async with sf.session() as session:
        await reset_schema(session)
        await seed(session)
        await session.commit()

        prov_repo = SQLProvenanceRepository(session)
        provenance = ProvenanceService(repo=prov_repo)
        runs = SQLIngestionRepository(session)
        service = IngestionService(provenance=provenance, provenance_repo=prov_repo, runs=runs)
        dataset = await prov_repo.get_dataset_by_name("statsbomb-open-data")
        assert dataset is not None

        yield {
            "sf": sf,
            "dataset_id": dataset.id,
            "service": service,
            "prov_repo": prov_repo,
            "runs": runs,
            "adapter": LocalArtifactAdapter(mirror, provider_version=_PROVIDER_VERSION),
            "store": LocalFileRawArtifactStore(store_root),
            "mirror": mirror,
            "session": session,
        }
    await sf.dispose()


def _dataset_id(env: dict[str, object]) -> DatasetId:
    """Re-wrap the UUID so identity checks work across repo round-trips."""
    return DatasetId(str(env["dataset_id"]))


async def _ingest(env: dict[str, object]) -> object:
    service: IngestionService = env["service"]
    run = await service.ingest_resource(
        dataset_id=_dataset_id(env),
        adapter=env["adapter"],
        store=env["store"],
        resource_ref=_OBJECT_KEY,
        object_key=_OBJECT_KEY,
        media_type=_MEDIA_TYPE,
        provider_version=_PROVIDER_VERSION,
        max_artifact_bytes=_MAX_RAW_ARTIFACT_BYTES,
    )
    # the service flushes; commit is the caller's job (as in production)
    await env["session"].commit()
    return run


def _sha() -> str:
    return hashlib.sha256(_BYTES).hexdigest()


async def test_named_source_lands_with_real_checksum(
    env: dict[str, object],
) -> None:
    run = await _ingest(env)
    assert run.state is IngestionState.READY_FOR_NORMALIZATION
    assert run.content_sha256 == _sha()

    manifest = await env["prov_repo"].get_raw_manifest_by_key(_OBJECT_KEY)
    assert manifest is not None
    assert manifest.content_sha256 == _sha()
    assert manifest.byte_size == len(_BYTES)
    assert manifest.purpose.value == "ingest"
    # bytes physically stored, not merely recorded
    assert await env["store"].read(_OBJECT_KEY) == _BYTES


async def test_reingest_identical_bytes_is_duplicate_noop(
    env: dict[str, object],
) -> None:
    await _ingest(env)
    second = await _ingest(env)
    assert second.state is IngestionState.STORED
    assert "duplicate" in (second.note or "")
    # exactly one manifest row and one stored object remain
    async with env["sf"].session() as session:
        count = await session.scalar(select(func.count()).select_from(text("raw_manifests")))
    assert count == 1
    assert env["store"].path_for(_OBJECT_KEY).is_file()


async def test_changed_bytes_same_key_refused_and_original_intact(
    env: dict[str, object],
) -> None:
    await _ingest(env)
    (env["mirror"] / _OBJECT_KEY).write_bytes(b'{"count": 401}')
    run = await _ingest(env)
    assert run.state is IngestionState.CHECKSUM_FAILED
    assert "different content" in (run.error_message or "")
    manifest = await env["prov_repo"].get_raw_manifest_by_key(_OBJECT_KEY)
    assert manifest is not None
    assert manifest.content_sha256 == _sha()


async def test_store_refuses_to_overwrite_existing_object(
    env: dict[str, object],
) -> None:
    store: LocalFileRawArtifactStore = env["store"]
    await store.save(_OBJECT_KEY, b"first")
    with pytest.raises(FileExistsError):
        await store.save(_OBJECT_KEY, b"second")
    assert await store.read(_OBJECT_KEY) == b"first"


async def test_oversize_artifact_is_recorded_not_stored(
    env: dict[str, object],
) -> None:
    service: IngestionService = env["service"]
    run = await service.ingest_resource(
        dataset_id=_dataset_id(env),
        adapter=env["adapter"],
        store=env["store"],
        resource_ref=_OBJECT_KEY,
        object_key=_OBJECT_KEY,
        media_type=_MEDIA_TYPE,
        provider_version=_PROVIDER_VERSION,
        max_artifact_bytes=4,
    )
    assert run.state is IngestionState.VALIDATION_FAILED
    assert "exceeds" in (run.error_message or "")
    assert await env["prov_repo"].get_raw_manifest_by_key(_OBJECT_KEY) is None
    assert not await env["store"].exists(_OBJECT_KEY)


async def test_missing_mirror_object_is_recorded_fetch_failure(
    env: dict[str, object],
) -> None:
    service: IngestionService = env["service"]
    run = await service.ingest_resource(
        dataset_id=_dataset_id(env),
        adapter=env["adapter"],
        store=env["store"],
        resource_ref="missing.json",
        object_key="missing.json",
        media_type=_MEDIA_TYPE,
        provider_version=_PROVIDER_VERSION,
        max_artifact_bytes=_MAX_RAW_ARTIFACT_BYTES,
    )
    assert run.state is IngestionState.FETCH_FAILED
    assert await env["prov_repo"].get_raw_manifest_by_key("missing.json") is None


async def test_blocked_dataset_is_denied_with_no_bytes_landed(
    env: dict[str, object],
) -> None:
    async with env["sf"].session() as session:
        await session.execute(
            text("UPDATE datasets SET status = 'blocked' WHERE id = :id"),
            {"id": env["dataset_id"].value},
        )
        await session.commit()
    run = await _ingest(env)
    assert run.state is IngestionState.LICENSE_DENIED
    assert await env["prov_repo"].get_raw_manifest_by_key(_OBJECT_KEY) is None
    assert not await env["store"].exists(_OBJECT_KEY)


async def test_known_uncounted_availability_survives_roundtrip_as_null(
    env: dict[str, object],
) -> None:
    service: IngestionService = env["service"]
    declaration = CapabilityDeclaration(
        dataset_id=_dataset_id(env),
        capability=DataCapability.SHOT_DATA,
        status=AvailabilityStatus.PROVIDED,
        count=None,  # available, coverage not yet counted — never coerced to 0
        notes="counts surfaced by the FAZ 022 adapter later",
    )
    await service.declare_capability(declaration)
    stored = await service.get_capability(
        dataset_id=_dataset_id(env), capability=DataCapability.SHOT_DATA
    )
    assert stored is not None
    assert stored.count is None
    assert stored.status is AvailabilityStatus.PROVIDED


async def test_seed_capabilities_expose_provided_and_not_provided(
    env: dict[str, object],
) -> None:
    service: IngestionService = env["service"]
    declared = await service.list_capabilities(_dataset_id(env))
    statuses = {decl.capability: decl.status for decl in declared}
    assert statuses[DataCapability.EVENT_DATA] is AvailabilityStatus.PROVIDED
    assert statuses[DataCapability.TRACKING_DATA] is AvailabilityStatus.NOT_PROVIDED
    event = next(d for d in declared if d.capability is DataCapability.EVENT_DATA)
    assert event.count is None


async def test_manifest_registry_remains_worm_after_faz21(
    env: dict[str, object],
) -> None:
    await _ingest(env)
    async with env["sf"].session() as session:
        # Which layer refuses the UPDATE depends on the connecting role, and
        # both are legitimate deployments of this suite:
        #   * as `scout_app` (what CI uses, and what production runs as) the
        #     GRANT check rejects it first — SQLSTATE 42501, insufficient
        #     privilege, so the trigger is never reached;
        #   * as the table owner (a common local setup) the privilege check
        #     passes and the WORM trigger fires instead — SQLSTATE 55000.
        # Asserting only one of them makes this test pass or fail on the
        # connection string rather than on the security property. What must
        # hold either way is that the manifest cannot be rewritten, so assert
        # the refusal and pin the sqlstate to those two known-good causes —
        # an unrelated DBAPIError still fails the test.
        # ProgrammingError subclasses DBAPIError, so this catches both.
        with pytest.raises(DBAPIError) as excinfo:
            await session.execute(text("UPDATE raw_manifests SET media_type = 'text/csv'"))
        sqlstate = getattr(excinfo.value.orig, "sqlstate", None)
        assert sqlstate in {"42501", "55000"}, f"unexpected refusal sqlstate {sqlstate!r}"
        await session.rollback()
        still = await session.scalar(text("SELECT media_type FROM raw_manifests LIMIT 1"))
    assert still == _MEDIA_TYPE
