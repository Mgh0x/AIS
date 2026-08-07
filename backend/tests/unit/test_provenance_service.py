"""Unit tests for FAZ 019 ProvenanceService with in-memory fake repository."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from scout.application.provenance import ProvenanceService, require_nonblank
from scout.common.errors import ConflictError, NotFoundError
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
    VerificationStatus,
)
from scout.shared import (
    DatasetId,
    IngestBlockedError,
    LicenseId,
    ProviderId,
)

_NOW = datetime(2026, 8, 6, tzinfo=UTC)


class FakeProvenanceRepo:
    def __init__(self):
        self.licenses: dict[str, License] = {}
        self.providers: dict[str, Provider] = {}
        self.datasets: dict[str, Dataset] = {}
        self.lineage: dict[str, LineageLink] = {}

    async def save_license(self, obj: License) -> None:
        self.licenses[obj.code] = obj

    async def get_license_by_code(self, code: str) -> License | None:
        return self.licenses.get(code)

    async def get_license_by_id(self, lic_id: LicenseId) -> License | None:
        for lic in self.licenses.values():
            if lic.id == lic_id:
                return lic
        return None

    async def list_licenses(self, *, limit: int, offset: int) -> object:
        from scout.application.ports import Paged

        items = list(self.licenses.values())
        return Paged(
            items=items[offset : offset + limit],
            total=len(items),
            page=1,
            page_size=limit,
        )

    async def save_provider(self, obj: Provider) -> None:
        self.providers[obj.name] = obj

    async def get_provider_by_id(self, pid: ProviderId) -> Provider | None:
        for p in self.providers.values():
            if p.id == pid:
                return p
        return None

    async def get_provider_by_name(self, name: str) -> Provider | None:
        return self.providers.get(name)

    async def list_providers(
        self, *, verification: VerificationStatus | None, limit: int, offset: int
    ) -> object:
        from scout.application.ports import Paged

        items = list(self.providers.values())
        if verification is not None:
            items = [p for p in items if p.verification == verification]
        return Paged(
            items=items[offset : offset + limit],
            total=len(items),
            page=1,
            page_size=limit,
        )

    async def save_dataset(self, obj: Dataset) -> None:
        self.datasets[obj.name] = obj

    async def get_dataset_by_id(self, did: DatasetId) -> Dataset | None:
        for d in self.datasets.values():
            if d.id == did:
                return d
        return None

    async def get_dataset_by_name(self, name: str) -> Dataset | None:
        return self.datasets.get(name)

    async def list_datasets(
        self, *, status: DatasetStatus | None, limit: int, offset: int
    ) -> object:
        from scout.application.ports import Paged

        items = list(self.datasets.values())
        if status is not None:
            items = [d for d in items if d.status == status]
        return Paged(
            items=items[offset : offset + limit],
            total=len(items),
            page=1,
            page_size=limit,
        )

    async def save_lineage(self, link: LineageLink) -> None:
        key = f"{link.artifact_type.value}:{link.artifact_ref}"
        self.lineage[key] = link

    async def get_lineage_by_ref(
        self, artifact_type: ArtifactType, artifact_ref: str
    ) -> LineageLink | None:
        return self.lineage.get(f"{artifact_type.value}:{artifact_ref}")

    async def list_lineage(
        self, *, dataset_id: DatasetId | None, limit: int, offset: int
    ) -> object:
        from scout.application.ports import Paged

        items = list(self.lineage.values())
        if dataset_id is not None:
            items = [lnk for lnk in items if lnk.dataset_id == dataset_id]
        return Paged(
            items=items[offset : offset + limit],
            total=len(items),
            page=1,
            page_size=limit,
        )


@pytest.fixture
def repo() -> FakeProvenanceRepo:
    return FakeProvenanceRepo()


@pytest.fixture
def service(repo: FakeProvenanceRepo) -> ProvenanceService:
    return ProvenanceService(repo)


@pytest.fixture
async def seeded(repo: FakeProvenanceRepo, service: ProvenanceService):
    lic = await service.register_license(
        code="cc0-1.0",
        name="CC0 1.0",
        family=LicenseFamily.PUBLIC_DOMAIN,
        attribution_required=False,
        commercial_allowed=True,
        redistribution_allowed=True,
        share_alike=False,
        ai_training_allowed=True,
        open_definition_conformant=True,
        url="https://example.com",
        notes="",
    )
    provider = await service.register_provider(
        name="TestSource",
        kind=ProviderKind.OFFICIAL,
        canonical_url="https://example.com",
    )
    dataset = await service.register_dataset(
        provider_id=provider.id,
        license_id=lic.id,
        name="test-dataset",
        coverage="All",
        attribution="Data provided by TestSource",
    )
    return lic, provider, dataset


class TestRegisterLicense:
    async def test_register_and_retrieve(self, service: ProvenanceService):
        lic = await service.register_license(
            code="mit",
            name="MIT License",
            family=LicenseFamily.CUSTOM,
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://opensource.org/licenses/MIT",
            notes="",
        )
        assert lic.code == "mit"
        assert lic.name == "MIT License"

    async def test_duplicate_code_conflict(self, service: ProvenanceService):
        await service.register_license(
            code="mit",
            name="MIT License",
            family=LicenseFamily.CUSTOM,
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://opensource.org/licenses/MIT",
            notes="",
        )
        with pytest.raises(ConflictError, match="already registered"):
            await service.register_license(
                code="mit",
                name="MIT License v2",
                family=LicenseFamily.CUSTOM,
                attribution_required=True,
                commercial_allowed=True,
                redistribution_allowed=True,
                share_alike=False,
                ai_training_allowed=True,
                open_definition_conformant=True,
                url="https://example.com",
                notes="",
            )

    async def test_blank_code_rejected(self, service: ProvenanceService):
        with pytest.raises(ValueError, match="license code"):
            await service.register_license(
                code="  ",
                name="Blank",
                family=LicenseFamily.CUSTOM,
                attribution_required=True,
                commercial_allowed=True,
                redistribution_allowed=True,
                share_alike=False,
                ai_training_allowed=True,
                open_definition_conformant=True,
                url="https://example.com",
                notes="",
            )


class TestRegisterProvider:
    async def test_register_provider(self, service: ProvenanceService):
        provider = await service.register_provider(
            name="StatsBomb",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://github.com/statsbomb/open-data",
        )
        assert provider.name == "StatsBomb"
        assert provider.verification == VerificationStatus.UNVERIFIED

    async def test_duplicate_name_conflict(self, service: ProvenanceService):
        await service.register_provider(
            name="StatsBomb",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://example.com",
        )
        with pytest.raises(ConflictError, match="already registered"):
            await service.register_provider(
                name="StatsBomb",
                kind=ProviderKind.COMMERCIAL,
                canonical_url="https://other.example.com",
            )


class TestRegisterDataset:
    async def test_register_dataset(self, seeded):
        _lic, _provider, dataset = seeded
        assert dataset.name == "test-dataset"
        assert dataset.status == DatasetStatus.DRAFT

    async def test_missing_license_raises(self, service: ProvenanceService):
        with pytest.raises(NotFoundError):
            await service.register_dataset(
                provider_id=ProviderId(),
                license_id=LicenseId(),
                name="orphan",
                coverage="All",
                attribution="Unknown",
            )

    async def test_duplicate_name_conflict(self, seeded):
        _lic, _provider, _dataset = seeded
        svc = ProvenanceService(FakeProvenanceRepo())
        lic2 = await svc.register_license(
            code="cc-by-4.0",
            name="CC BY 4.0",
            family=LicenseFamily.CREATIVE_COMMONS,
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://creativecommons.org/licenses/by/4.0/",
            notes="",
        )
        prov = await svc.register_provider(
            name="other-source",
            kind=ProviderKind.COMMERCIAL,
            canonical_url="https://example.com",
        )
        await svc.register_dataset(
            provider_id=prov.id,
            license_id=lic2.id,
            name="test-dataset",
            coverage="All",
            attribution="Data by OtherSource",
        )
        with pytest.raises(ConflictError, match="already registered"):
            await svc.register_dataset(
                provider_id=prov.id,
                license_id=lic2.id,
                name="test-dataset",
                coverage="Another scope",
                attribution="Duplicate",
            )


class TestVerifyProvider:
    async def test_verify_unverified_provider(self, seeded):
        _lic, provider, _dataset = seeded
        assert provider.verification == VerificationStatus.UNVERIFIED
        # Re-register and verify
        svc = ProvenanceService(FakeProvenanceRepo())
        prov = await svc.register_provider(
            name="StatsBomb",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://example.com",
        )
        verified = await svc.verify_provider(prov.id, verification_ref="vetted-001")
        assert verified.verification == VerificationStatus.VERIFIED
        assert verified.verified_at is not None


class TestVerifyDataset:
    async def test_verify_draft_dataset(self, seeded):
        _lic, _provider, dataset = seeded
        assert dataset.status == DatasetStatus.DRAFT

        # Create service with same repo to verify
        service = ProvenanceService(FakeProvenanceRepo())
        lic = await service.register_license(
            code="cc-by-4.0",
            name="CC BY 4.0",
            family=LicenseFamily.CREATIVE_COMMONS,
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://creativecommons.org/licenses/by/4.0/",
            notes="",
        )
        prov = await service.register_provider(
            name="TestSource",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://example.com",
        )
        ds = await service.register_dataset(
            provider_id=prov.id,
            license_id=lic.id,
            name="to-verify",
            coverage="All",
            attribution="TestOrg",
        )
        verified = await service.verify_dataset(
            ds.id, verification_ref="legal-review-001", notes="Approved"
        )
        assert verified.status == DatasetStatus.VERIFIED
        assert verified.verification_ref == "legal-review-001"


class TestCompliance:
    async def test_compliance_returns_profile(self, seeded):
        _lic, _provider, _dataset = seeded
        service = ProvenanceService(FakeProvenanceRepo())
        # Re-register with verified provider
        lt = await service.register_license(
            code="cc0-1.0",
            name="CC0 1.0",
            family=LicenseFamily.PUBLIC_DOMAIN,
            attribution_required=False,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://creativecommons.org",
            notes="",
        )
        prov = await service.register_provider(
            name="VerifiedVendor",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://verified.example",
        )
        # Verify the provider
        verified_prov = await service.verify_provider(prov.id, verification_ref="vetted-001")
        ds = await service.register_dataset(
            provider_id=verified_prov.id,
            license_id=lt.id,
            name="compliant-ds",
            coverage="World",
            attribution="Attribution text here",
        )
        verified_ds = await service.verify_dataset(ds.id, verification_ref="ds-vetted-001")
        profile = await service.compliance(verified_ds.id)
        assert profile.ingest_allowed is True

    async def test_assert_ingest_allowed_raises_blocked(self, service: ProvenanceService):
        # Unverified provider + no recorded obligations should be blocked
        lic = await service.register_license(
            code="custom-null",
            name="All-None License",
            family=LicenseFamily.CUSTOM,
            attribution_required=None,
            commercial_allowed=None,
            redistribution_allowed=None,
            share_alike=None,
            ai_training_allowed=None,
            open_definition_conformant=None,
            url="https://example.com/none",
            notes="",
        )
        prov = await service.register_provider(
            name="ShadyVendor",
            kind=ProviderKind.OTHER,
            canonical_url="https://shady.example",
        )
        ds = await service.register_dataset(
            provider_id=prov.id,
            license_id=lic.id,
            name="shady-dataset",
            coverage="All",
            attribution="Source: ShadyVendor",
        )
        await service.verify_dataset(ds.id, verification_ref="sketchy-approval")
        with pytest.raises(IngestBlockedError):
            await service.assert_ingest_allowed(ds.id, purpose=DataUsePurpose.INGEST)


class TestLineage:
    async def test_link_lineage(self, seeded):
        _lic, _provider, _dataset = seeded
        service = ProvenanceService(FakeProvenanceRepo())
        # Re-create with same data
        lt = await service.register_license(
            code="cc0-1.0",
            name="CC0 1.0",
            family=LicenseFamily.PUBLIC_DOMAIN,
            attribution_required=False,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://example.com",
            notes="",
        )
        prov = await service.register_provider(
            name="LineageSrc",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://lineage.example",
        )
        ds = await service.register_dataset(
            provider_id=prov.id,
            license_id=lt.id,
            name="raw-dataset",
            coverage="Competitions",
            attribution="LineageSrc data",
        )
        link = await service.link_lineage(
            dataset_id=ds.id,
            artifact_type=ArtifactType.RAW,
            artifact_ref="matches/1.json",
            created_by="ingest-svc",
        )
        assert link.artifact_type == ArtifactType.RAW
        assert link.artifact_ref == "matches/1.json"
        assert link.created_by == "ingest-svc"

    async def test_duplicate_lineage_conflict(self, seeded):
        _lic, _provider, _dataset = seeded
        service = ProvenanceService(FakeProvenanceRepo())
        lt = await service.register_license(
            code="cc0-1.0",
            name="CC0 1.0",
            family=LicenseFamily.PUBLIC_DOMAIN,
            attribution_required=False,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            open_definition_conformant=True,
            url="https://example.com",
            notes="",
        )
        prov = await service.register_provider(
            name="LineSrc",
            kind=ProviderKind.OFFICIAL,
            canonical_url="https://line.example",
        )
        ds = await service.register_dataset(
            provider_id=prov.id,
            license_id=lt.id,
            name="raw-data",
            coverage="All",
            attribution="Source",
        )
        await service.link_lineage(
            dataset_id=ds.id,
            artifact_type=ArtifactType.RAW,
            artifact_ref="matches/1.json",
        )
        with pytest.raises(ConflictError, match="already exists"):
            await service.link_lineage(
                dataset_id=ds.id,
                artifact_type=ArtifactType.RAW,
                artifact_ref="matches/1.json",
            )


class TestRequireNonblank:
    def test_blank_rejected(self):
        with pytest.raises(ValueError, match="name"):
            require_nonblank("", "name")
        with pytest.raises(ValueError, match="name"):
            require_nonblank("   ", "name")

    def test_valid_passes(self):
        require_nonblank("hello", "name")
