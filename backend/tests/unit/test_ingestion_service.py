"""Unit tests for FAZ 021 IngestionService with in-memory fakes."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import pytest

from scout.application.ingestion import _WARN_THRESHOLD_RATIO, IngestionService
from scout.application.ingestion_ports import RawPayload
from scout.application.provenance import ProvenanceService
from scout.domain.ingestion import (
    AvailabilityStatus,
    CapabilityDeclaration,
    DataCapability,
    IngestionState,
)
from scout.domain.provenance import (
    ArtifactType,
    Dataset,
    DatasetStatus,
    DataUsePurpose,
    License,
    LicenseFamily,
    LineageLink,
    Provider,
    ProviderKind,
    RawManifest,
    VerificationStatus,
)
from scout.shared import DatasetId, LicenseId, ProviderId

_NOW = datetime(2026, 8, 6, tzinfo=UTC)
_OBJECT_KEY = "competitions.json"


# --------------------------------------------------------------------- fakes

CONTENT_KEY = "sample.json"


class FakeProvenanceRepo:
    """In-memory ProvenanceRepository with pre-loaded verified governance."""

    def __init__(self, *, commercial_allowed: bool | None = None) -> None:
        self.licenses: list[License] = []
        self.providers: list[Provider] = []
        self.datasets: list[Dataset] = []
        self.manifests: dict[str, RawManifest] = {}
        self.lineage: list[LineageLink] = []

        lic = License(
            id=LicenseId(),
            code="test-license",
            name="Test License",
            family=LicenseFamily.CUSTOM,
            attribution_required=True,
            commercial_allowed=commercial_allowed,
            redistribution_allowed=True,
            share_alike=None,
            ai_training_allowed=None,
            open_definition_conformant=None,
            url="https://example.test/license",
            created_at=_NOW,
        )
        prov = Provider(
            id=ProviderId(),
            name="test-provider",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://example.test",
            verification=VerificationStatus.VERIFIED,
            created_at=_NOW,
        )
        ds = Dataset(
            id=DatasetId(),
            provider_id=prov.id,
            license_id=lic.id,
            name="test-dataset",
            coverage="test",
            attribution="attrs",
            permitted_uses={"ingest": True, "derive": True},
            export_restrictions={},
            status=DatasetStatus.VERIFIED,
            verified_at=_NOW,
            verification_ref="test",
            created_at=_NOW,
        )
        self.licenses.append(lic)
        self.providers.append(prov)
        self.datasets.append(ds)
        self.dataset = ds
        self.dataset_id = ds.id

    # ---- persistence the service relies on

    async def save_license(self, obj: License) -> None:
        self.licenses.append(obj)

    async def save_provider(self, obj: Provider) -> None:
        self.providers.append(obj)

    async def save_dataset(self, obj: Dataset) -> None:
        self.datasets.append(obj)

    async def save_lineage(self, link: LineageLink) -> None:
        self.lineage.append(link)

    async def save_raw_manifest(self, manifest: RawManifest) -> None:
        self.manifests[manifest.object_key] = manifest

    async def get_raw_manifest_by_key(self, object_key: str) -> RawManifest | None:
        return self.manifests.get(object_key)

    async def get_license_by_id(self, license_id: LicenseId) -> License | None:
        return next((lic for lic in self.licenses if lic.id == license_id), None)

    async def get_license_by_code(self, code: str) -> License | None:
        return next((lic for lic in self.licenses if lic.code == code), None)

    async def list_licenses(self, *, limit: int, offset: int) -> object:
        return None

    async def get_provider_by_id(self, pid: ProviderId) -> Provider | None:
        return next((p for p in self.providers if p.id == pid), None)

    async def get_provider_by_name(self, name: str) -> Provider | None:
        return next((p for p in self.providers if p.name == name), None)

    async def list_providers(self, *, verification=None, limit: int, offset: int) -> object:
        return None

    async def get_dataset_by_id(self, did: DatasetId) -> Dataset | None:
        return next((d for d in self.datasets if d.id == did), None)

    async def get_dataset_by_name(self, name: str) -> Dataset | None:
        return next((d for d in self.datasets if d.name == name), None)

    async def list_datasets(self, *, status=None, limit: int, offset: int) -> object:
        return None

    async def get_lineage_by_ref(
        self, artifact_type: ArtifactType, artifact_ref: str
    ) -> LineageLink | None:
        return next((x for x in self.lineage if x.artifact_ref == artifact_ref), None)

    async def list_lineage(self, *, dataset_id=None, limit: int, offset: int) -> object:
        return None


class FakeRunsRepo:
    def __init__(self) -> None:
        self.runs: dict[tuple[str, str], object] = {}
        self.capabilities: dict[tuple[str, str], CapabilityDeclaration] = {}

    async def save_run(self, run) -> None:
        key = (str(run.dataset_id.value), run.object_key)
        self.runs[key] = run

    async def get_run_by_key(self, dataset_id: DatasetId, object_key: str) -> object | None:
        return self.runs.get((str(dataset_id.value), object_key))

    async def save_capability(self, declaration: CapabilityDeclaration) -> None:
        key = (
            str(declaration.dataset_id.value),
            declaration.capability.value,
            str(declaration.competition_id.value) if declaration.competition_id else "",
            str(declaration.season_id.value) if declaration.season_id else "",
        )
        self.capabilities[key] = declaration

    async def get_capability(
        self,
        *,
        dataset_id: DatasetId,
        capability: DataCapability,
        competition_id=None,
        season_id=None,
    ) -> CapabilityDeclaration | None:
        key = (
            str(dataset_id.value),
            capability.value,
            str(competition_id.value) if competition_id else "",
            str(season_id.value) if season_id else "",
        )
        return self.capabilities.get(key)

    async def list_capabilities(self, dataset_id: DatasetId) -> list[CapabilityDeclaration]:
        return [c for k, c in self.capabilities.items() if k[0] == str(dataset_id.value)]


class FakeStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_save = False

    async def save(self, object_key: str, content: bytes) -> None:
        if self.fail_save:
            raise OSError("disk full")
        self.objects[object_key] = content

    async def exists(self, object_key: str) -> bool:
        return object_key in self.objects

    async def read(self, object_key: str) -> bytes | None:
        return self.objects.get(object_key)


class FakeAdapter:
    def __init__(
        self,
        *,
        content: bytes,
        object_key: str = CONTENT_KEY,
        purpose: DataUsePurpose = DataUsePurpose.INGEST,
        verify_digest: str | None = None,
        fetch_error: Exception | None = None,
        verify_error: Exception | None = None,
    ) -> None:
        self.content = content
        self._object_key = object_key
        self._purpose = purpose
        self._verify_digest = verify_digest
        self._raise_fetch = fetch_error
        self._raise_verify = verify_error

    async def fetch(self, *, resource_ref: str) -> RawPayload:
        if self._raise_fetch is not None:
            raise self._raise_fetch
        return RawPayload(
            object_key=self._object_key,
            content=self.content,
            media_type="application/json",
            provider_version="v2",
            acquired_at=_NOW,
        )

    async def verify(self, payload: RawPayload) -> str:
        if self._raise_verify is not None:
            raise self._raise_verify
        if self._verify_digest is not None:
            return self._verify_digest
        return hashlib.sha256(payload.content).hexdigest()

    def declared_purpose(self) -> DataUsePurpose:
        return self._purpose


def _build(commercial_allowed=True):
    prov_repo = FakeProvenanceRepo(commercial_allowed=commercial_allowed)
    provenance = ProvenanceService(repo=prov_repo)
    runs = FakeRunsRepo()
    service = IngestionService(provenance=provenance, provenance_repo=prov_repo, runs=runs)
    return prov_repo, service, runs


# ------------------------------------------------------------------- tests


@pytest.mark.asyncio
async def test_ingest_success_lands_real_checksum_and_manifest():
    content = b'{"name": "competitions"}'
    prov_repo, service, _runs = _build()
    adapter = FakeAdapter(content=content)
    store = FakeStore()
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v2",
    )
    assert run.state is IngestionState.READY_FOR_NORMALIZATION
    assert run.content_sha256 == hashlib.sha256(content).hexdigest()
    assert run.byte_size == len(content)
    manifest = prov_repo.manifests[CONTENT_KEY]
    assert manifest.content_sha256 == hashlib.sha256(content).hexdigest()
    assert manifest.object_key == CONTENT_KEY
    assert manifest.byte_size == len(content)
    assert manifest.purpose is DataUsePurpose.INGEST
    assert store.objects[CONTENT_KEY] == content


@pytest.mark.asyncio
async def test_ingest_second_same_content_is_noop():
    prov_repo, service, _runs = _build()
    content = b"same"
    store = FakeStore()
    adapter = FakeAdapter(content=content)
    first = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v2",
    )
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v2",
    )
    assert first.state is IngestionState.READY_FOR_NORMALIZATION
    assert run.state is IngestionState.STORED
    assert "duplicate content" in (run.note or "")
    assert len(prov_repo.manifests) == 1
    assert len(store.objects) == 1


@pytest.mark.asyncio
async def test_changed_content_same_key_is_checksum_conflict():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    adapter = FakeAdapter(content=b"v1")
    await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    adapter_v2 = FakeAdapter(content=b"v2")
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter_v2,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v2",
    )
    assert run.state is IngestionState.CHECKSUM_FAILED
    assert "versioned object_key" in (run.error_message or "")
    assert len(prov_repo.manifests) == 1  # WORM: original untouched


@pytest.mark.asyncio
async def test_lying_adapter_digest_is_checksum_failed():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    adapter = FakeAdapter(content=b"payload", verify_digest="0" * 64)
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    assert run.state is IngestionState.CHECKSUM_FAILED
    assert "does not match computed digest" in (run.error_message or "")
    assert store.objects == {}


@pytest.mark.asyncio
async def test_license_denied_records_state_and_writes_nothing():
    prov_repo, service, _runs = _build()
    # gate blocks: dataset is fine, but simulate a mid-flight revocation by
    # flipping the dataset status after building the service is overkill —
    # instead point at a blocked dataset directly.
    blocked = Dataset(
        id=DatasetId(),
        provider_id=prov_repo.datasets[0].provider_id,
        license_id=prov_repo.datasets[0].license_id,
        name="blocked-dataset",
        coverage="x",
        attribution="a",
        permitted_uses={},
        export_restrictions={},
        status=DatasetStatus.BLOCKED,
        verified_at=None,
        verification_ref="",
    )
    prov_repo.datasets.append(blocked)
    store = FakeStore()
    adapter = FakeAdapter(content=b"x")
    run = await service.ingest_resource(
        dataset_id=blocked.id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    assert run.state is IngestionState.LICENSE_DENIED
    assert "blocked" in (run.error_message or "")
    assert prov_repo.manifests == {}
    assert store.objects == {}


@pytest.mark.asyncio
async def test_commercial_purpose_blocked_for_limited_license():
    prov_repo, service, _runs = _build(commercial_allowed=False)
    store = FakeStore()
    adapter = FakeAdapter(content=b"x", purpose=DataUsePurpose.COMMERCIAL_PRODUCT)
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    assert run.state is IngestionState.LICENSE_DENIED
    assert "does not authorize commercial product use" in (run.error_message or "")


@pytest.mark.asyncio
async def test_fetch_failure_is_recorded():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    adapter = FakeAdapter(content=b"x", fetch_error=FileNotFoundError("missing"))
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    assert run.state is IngestionState.FETCH_FAILED
    assert "missing" in (run.error_message or "")
    assert prov_repo.manifests == {}


@pytest.mark.asyncio
async def test_oversize_artifact_rejected():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    adapter = FakeAdapter(content=b"x" * 500)
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
        max_artifact_bytes=100,
    )
    assert run.state is IngestionState.VALIDATION_FAILED
    assert "exceeds the configured maximum" in (run.error_message or "")
    assert store.objects == {}


@pytest.mark.asyncio
async def test_near_limit_warning_is_recorded():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    limit = 1000
    content = b"y" * int(limit * _WARN_THRESHOLD_RATIO)
    adapter = FakeAdapter(content=content)
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
        max_artifact_bytes=limit,
    )
    assert run.state is IngestionState.READY_FOR_NORMALIZATION
    assert run.warning is not None
    assert "size limit" in run.warning


@pytest.mark.asyncio
async def test_storage_failure_is_recorded():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    store.fail_save = True
    adapter = FakeAdapter(content=b"x")
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    assert run.state is IngestionState.STORAGE_FAILED
    assert prov_repo.manifests == {}


@pytest.mark.asyncio
async def test_capability_round_trip_zero_vs_unknown():
    prov_repo, service, _runs = _build()
    provided_unknown = CapabilityDeclaration(
        dataset_id=prov_repo.dataset_id,
        capability=DataCapability.SHOT_DATA,
        status=AvailabilityStatus.PROVIDED,
    )
    provided_zero = CapabilityDeclaration(
        dataset_id=prov_repo.dataset_id,
        capability=DataCapability.SHOT_DATA,
        status=AvailabilityStatus.PROVIDED,
        count=0,
    )
    # same scope -> upsert replaces, preserving the None count semantics
    await service.declare_capability(provided_unknown)
    await service.declare_capability(provided_zero)
    loaded = await service.get_capability(
        dataset_id=prov_repo.dataset_id, capability=DataCapability.SHOT_DATA
    )
    assert loaded is not None
    assert loaded.count == 0  # zero survives
    assert loaded.status is AvailabilityStatus.PROVIDED


@pytest.mark.asyncio
async def test_capability_list_scoped_by_dataset():
    prov_repo, service, _runs = _build()
    other = DatasetId()
    await service.declare_capability(
        CapabilityDeclaration(
            dataset_id=prov_repo.dataset_id,
            capability=DataCapability.TRACKING_DATA,
            status=AvailabilityStatus.NOT_PROVIDED,
        )
    )
    await service.declare_capability(
        CapabilityDeclaration(
            dataset_id=other,
            capability=DataCapability.TRACKING_DATA,
            status=AvailabilityStatus.PROVIDED,
        )
    )
    only_mine = await service.list_capabilities(prov_repo.dataset_id)
    assert len(only_mine) == 1
    assert only_mine[0].capability is DataCapability.TRACKING_DATA
    assert only_mine[0].status is AvailabilityStatus.NOT_PROVIDED


@pytest.mark.asyncio
async def test_verify_error_recorded():
    prov_repo, service, _runs = _build()
    store = FakeStore()
    adapter = FakeAdapter(content=b"x", verify_error=ValueError("boom"))
    run = await service.ingest_resource(
        dataset_id=prov_repo.dataset_id,
        adapter=adapter,
        store=store,
        resource_ref=CONTENT_KEY,
        object_key=CONTENT_KEY,
        media_type="application/json",
        provider_version="v1",
    )
    assert run.state is IngestionState.CHECKSUM_FAILED
    assert prov_repo.manifests == {}
