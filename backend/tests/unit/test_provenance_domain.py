"""Unit tests for FAZ 019 provenance domain entities and compliance builder."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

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
    build_compliance_profile,
)
from scout.shared import DatasetId, LicenseId, LineageId, ProviderId

_NOW = datetime(2026, 8, 6, tzinfo=UTC)


def _public_domain_license(**overrides: object) -> License:
    kwargs = {
        "id": LicenseId(),
        "code": "cc0-1.0",
        "name": "CC0 1.0 Universal",
        "family": LicenseFamily.PUBLIC_DOMAIN,
        "attribution_required": False,
        "commercial_allowed": True,
        "redistribution_allowed": True,
        "share_alike": False,
        "ai_training_allowed": True,
        "open_definition_conformant": True,
        "url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return License(**kwargs)


def _commercial_license(**overrides: object) -> License:
    kwargs = {
        "id": LicenseId(),
        "code": "commercial-proprietary",
        "name": "Commercial Proprietary Agreement",
        "family": LicenseFamily.COMMERCIAL,
        "attribution_required": None,
        "commercial_allowed": None,
        "redistribution_allowed": None,
        "share_alike": None,
        "ai_training_allowed": None,
        "open_definition_conformant": False,
        "url": "",
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return License(**kwargs)


def _cc_by_sa_license(**overrides: object) -> License:
    kwargs = {
        "id": LicenseId(),
        "code": "cc-by-sa-4.0",
        "name": "CC BY-SA 4.0",
        "family": LicenseFamily.CREATIVE_COMMONS,
        "attribution_required": True,
        "commercial_allowed": True,
        "redistribution_allowed": True,
        "share_alike": True,
        "ai_training_allowed": True,
        "open_definition_conformant": True,
        "url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return License(**kwargs)


def _cc_by_nc_sa_license(**overrides: object) -> License:
    kwargs = {
        "id": LicenseId(),
        "code": "cc-by-nc-sa-4.0",
        "name": "CC BY-NC-SA 4.0",
        "family": LicenseFamily.CREATIVE_COMMONS,
        "attribution_required": True,
        "commercial_allowed": False,
        "redistribution_allowed": True,
        "share_alike": True,
        "ai_training_allowed": False,
        "open_definition_conformant": False,
        "url": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return License(**kwargs)


def _verified_provider(**overrides: object) -> Provider:
    kwargs = {
        "id": ProviderId(),
        "name": "StatsBomb",
        "kind": ProviderKind.OFFICIAL,
        "canonical_url": "https://github.com/statsbomb/open-data",
        "verification": VerificationStatus.VERIFIED,
        "contact_email": "open@statsbomb.com",
        "verified_at": _NOW,
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return Provider(**kwargs)


def _unverified_provider(**overrides: object) -> Provider:
    kwargs = {
        "id": ProviderId(),
        "name": "UnknownSource",
        "kind": ProviderKind.OTHER,
        "canonical_url": "https://example.com/",
        "verification": VerificationStatus.UNVERIFIED,
        "contact_email": None,
        "verified_at": None,
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return Provider(**kwargs)


def _blocked_provider(**overrides: object) -> Provider:
    kwargs = {
        "id": ProviderId(),
        "name": "SketchVendor",
        "kind": ProviderKind.OTHER,
        "canonical_url": "https://sketch.vendor/",
        "verification": VerificationStatus.BLOCKED,
        "contact_email": None,
        "verified_at": None,
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return Provider(**kwargs)


def _dataset(provider: Provider, license_obj: License, **overrides: object) -> Dataset:
    kwargs = {
        "id": DatasetId(),
        "provider_id": provider.id,
        "license_id": license_obj.id,
        "name": "test-open-data",
        "coverage": "All competitions",
        "attribution": "Data provided by TestOrg via TestOrg Open Data",
        "permitted_uses": {"research": True},
        "export_restrictions": {},
        "status": DatasetStatus.VERIFIED,
        "verified_at": _NOW,
        "verification_ref": "test-verification",
        "notes": "",
        "source": "test",
        "created_at": _NOW,
    }
    kwargs.update(overrides)
    return Dataset(**kwargs)


class TestBuildComplianceProfile:
    def test_public_domain_ingest_allowed_no_restrictions(self):
        license_obj = _public_domain_license()
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is True
        assert profile.blockers == ()
        assert profile.restrictions == ()
        assert profile.commercial_allowed is True
        assert profile.redistribution_allowed is True
        assert profile.ai_training_allowed is True
        assert profile.export_allowed is True

    def test_unverified_provider_is_restriction_blocker(self):
        license_obj = _public_domain_license()
        provider = _unverified_provider()
        dataset = _dataset(provider, license_obj, status=DatasetStatus.VERIFIED)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is False
        assert "provider 'UnknownSource' is unverified" in profile.blockers

    def test_blocked_provider_disallows_ingest(self):
        license_obj = _public_domain_license()
        provider = _blocked_provider()
        dataset = _dataset(provider, license_obj, status=DatasetStatus.VERIFIED)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is False
        assert any("blocked" in b for b in profile.blockers)

    def test_draft_dataset_is_blocker(self):
        license_obj = _public_domain_license()
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj, status=DatasetStatus.DRAFT)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is False
        assert any("not verified" in b for b in profile.blockers)

    def test_empty_attribution_is_blocker(self):
        license_obj = _cc_by_sa_license()  # attribution_required=True
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj, attribution="")

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is False
        assert any("attribution" in b.lower() for b in profile.blockers)

    def test_nc_license_restricts_commercial_and_ai(self):
        license_obj = _cc_by_nc_sa_license()
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is True
        assert profile.commercial_allowed is False
        assert profile.ai_training_allowed is False
        assert any("commercial use is not permitted" in r.lower() for r in profile.restrictions)
        assert any("training models" in r.lower() for r in profile.restrictions)

    def test_tri_state_null_obligations_blocker(self):
        license_obj = _commercial_license()  # all obligations None -> unknown
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is False
        assert any("has no recorded obligations" in b for b in profile.blockers)

    def test_share_alike_with_export_restriction_flags_no_export(self):
        license_obj = _cc_by_sa_license()
        provider = _verified_provider()
        dataset = _dataset(
            provider, license_obj, export_restrictions={"redistribution": "prohibited"}
        )

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.export_allowed is False
        assert any("redistribution" in r.lower() for r in profile.restrictions)

    def test_ingest_allowed_with_share_alike_restriction(self):
        license_obj = _cc_by_sa_license()
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj)

        profile = build_compliance_profile(
            license_obj=license_obj, provider=provider, dataset=dataset
        )

        assert profile.ingest_allowed is True
        assert any(
            "derivatives" in r.lower() and "share" in r.lower() for r in profile.restrictions
        )

    def test_unknown_model_training_rights_block_training(self):
        license_obj = _public_domain_license(ai_training_allowed=None)
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj)
        profile = build_compliance_profile(
            license_obj=license_obj,
            provider=provider,
            dataset=dataset,
            purpose=DataUsePurpose.MODEL_TRAINING,
        )
        assert profile.ingest_allowed is False
        assert any("model training" in blocker for blocker in profile.blockers)

    def test_dataset_permission_false_blocks_purpose(self):
        license_obj = _public_domain_license()
        provider = _verified_provider()
        dataset = _dataset(provider, license_obj, permitted_uses={"ai_training": False})
        profile = build_compliance_profile(
            license_obj=license_obj,
            provider=provider,
            dataset=dataset,
            purpose=DataUsePurpose.MODEL_TRAINING,
        )
        assert profile.ingest_allowed is False
        assert any("does not permit" in blocker for blocker in profile.blockers)


class TestLineageLink:
    def test_lineage_creation(self):
        dataset_id = DatasetId()
        link = LineageLink(
            id=LineageId(),
            dataset_id=dataset_id,
            artifact_type=ArtifactType.RAW,
            artifact_ref="matches/1.json",
            created_by="system",
            created_at=_NOW,
        )
        assert link.dataset_id == dataset_id
        assert link.artifact_type == ArtifactType.RAW
        assert link.artifact_ref == "matches/1.json"


class TestRawManifest:
    def test_manifest_requires_digest_and_is_immutable(self):
        manifest = RawManifest(
            id=LineageId(),
            dataset_id=DatasetId(),
            object_key="matches/1.json",
            content_sha256="a" * 64,
            byte_size=10,
            media_type="application/json",
            acquired_at=_NOW,
            provider_version="provider-v1",
            purpose=DataUsePurpose.INGEST,
        )
        assert manifest.immutable is True

    def test_manifest_rejects_path_traversal(self):
        with pytest.raises(ValueError, match="object_key"):
            RawManifest(
                id=LineageId(),
                dataset_id=DatasetId(),
                object_key="../secret.json",
                content_sha256="a" * 64,
                byte_size=10,
                media_type="application/json",
                acquired_at=_NOW,
                provider_version="provider-v1",
                purpose=DataUsePurpose.INGEST,
            )


class TestLicenseDomain:
    def test_license_creation(self):
        lic = _public_domain_license()
        assert lic.code == "cc0-1.0"
        assert lic.family == LicenseFamily.PUBLIC_DOMAIN
        assert lic.open_definition_conformant is True

    def test_license_with_tri_state_booleans(self):
        lic = _commercial_license()
        assert lic.attribution_required is None
        assert lic.commercial_allowed is None


class TestProviderDomain:
    def test_verified_provider(self):
        provider = _verified_provider()
        assert provider.verification == VerificationStatus.VERIFIED
        assert provider.verified_at is not None

    def test_unverified_provider_defaults(self):
        provider = _unverified_provider()
        assert provider.verification == VerificationStatus.UNVERIFIED
        assert provider.verified_at is None
