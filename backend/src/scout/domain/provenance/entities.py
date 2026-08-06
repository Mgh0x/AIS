"""Data Provenance & Licensing domain (FAZ 019).

The *licensing ledger* is the executable spine of RISK-008: no provider
adapter may ingest a byte until the dataset it targets has a verified
registration — a provider, a license with machine-readable obligations, an
attribution string and export restrictions. This module holds the entities
(`License`, `Provider`, `Dataset`, `LineageLink`) and the pure
`build_compliance_profile`/gate computation; persistence and the service live
in the application/infrastructure layers.

Design notes (research R2026-015):
- Licenses carry exact, machine-ready obligation flags, tri-state
  (`bool | None`) because a custom user agreement can be silent on an axis —
  guessing a right (e.g. "commercial allowed" for the StatsBomb user
  agreement) is exactly the compliance failure this ledger exists to prevent.
  "Unknown" surfaces as a restriction, never as a granted right.
- "database vs work produced from a database" (ODbL share-alike) is encoded
  by keeping dataset/export restrictions separate from license obligations:
  the license says whether *redistribution of the data* is allowed; the
  dataset record may narrow it further.
- Attribution is a first-class, non-empty string on every dataset.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from scout.shared import DatasetId, LicenseId, LineageId, ProviderId, SourceVersion, StrEnum_


class LicenseFamily(StrEnum_):
    CREATIVE_COMMONS = "creative-commons"
    OPEN_DATA_COMMONS = "open-data-commons"
    PUBLIC_DOMAIN = "public-domain"
    COMMERCIAL = "commercial"
    CUSTOM = "custom"
    UNKNOWN = "unknown"


class ProviderKind(StrEnum_):
    OFFICIAL = "official"
    COMMERCIAL = "commercial"
    OPEN = "open"
    AGGREGATOR = "aggregator"
    MARKET = "market"
    OTHER = "other"
    UNKNOWN = "unknown"


class VerificationStatus(StrEnum_):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    BLOCKED = "blocked"


class DatasetStatus(StrEnum_):
    DRAFT = "draft"
    VERIFIED = "verified"
    BLOCKED = "blocked"


class ArtifactType(StrEnum_):
    """Granularity of a lineage binding (FAZ 023 replays raw manifests against these)."""

    RAW = "raw"
    EVENT = "event"
    TRACKING = "tracking"
    DERIVED = "derived"
    MARKET = "market"


class DataUsePurpose(StrEnum_):
    """The operation for which a dataset authorization is requested."""

    INGEST = "ingest"
    DERIVE = "derive"
    COMMERCIAL_PRODUCT = "commercial_product"
    MODEL_TRAINING = "model_training"
    EXPORT = "export"
    REDISTRIBUTION = "redistribution"


@dataclass(frozen=True, slots=True)
class License:
    """A registered licence/ agreement with explicit obligation flags.

    ``None`` on a flag means "the recorded terms are silent or unverified on
    this axis" — never a grant. The registry enforces machine-readable truth;
    opinions live in ``notes``.
    """

    id: LicenseId
    code: str
    name: str
    family: LicenseFamily
    attribution_required: bool | None
    commercial_allowed: bool | None
    redistribution_allowed: bool | None
    share_alike: bool | None
    ai_training_allowed: bool | None
    open_definition_conformant: bool | None
    url: str
    notes: str = ""
    source: SourceVersion | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Provider:
    """A data source (official league partner, commercial vendor, open repo...)."""

    id: ProviderId
    name: str
    kind: ProviderKind
    canonical_url: str
    verification: VerificationStatus
    contact_email: str | None = None
    verified_at: datetime | None = None
    verification_ref: str = ""
    notes: str = ""
    source: SourceVersion | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Dataset:
    """One concrete, licensable data offering from a provider.

    ``permitted_uses`` / ``export_restrictions`` carry *dataset-level* terms
    that narrow (never widen) the license. ``attribution`` is the exact string
    that must accompany "publish/share/distribute research based on this data"
    (e.g. StatsBomb's "state the data source as StatsBomb and use our logo").
    """

    id: DatasetId
    provider_id: ProviderId
    license_id: LicenseId
    name: str
    coverage: str
    attribution: str
    permitted_uses: dict[str, object]
    export_restrictions: dict[str, object]
    status: DatasetStatus
    verified_at: datetime | None
    verification_ref: str
    notes: str = ""
    source: SourceVersion | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class LineageLink:
    """Binds a persisted artifact (raw payload, derived table tip /parquet) to a dataset.

    FAZ 023 (immutable raw lake) turns these bindings into the replay source:
    every raw payload carries a manifest whose dataset must resolve here.
    """

    id: LineageId
    dataset_id: DatasetId
    artifact_type: ArtifactType
    artifact_ref: str
    created_by: str = "system"
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class RawManifest:
    """Immutable identity and authorization record for one raw object."""

    id: LineageId
    dataset_id: DatasetId
    object_key: str
    content_sha256: str
    byte_size: int
    media_type: str
    acquired_at: datetime
    provider_version: str
    purpose: DataUsePurpose
    immutable: bool = True
    source: SourceVersion | None = None

    def __post_init__(self) -> None:
        if not self.object_key or self.object_key.startswith("/") or ".." in self.object_key:
            raise ValueError("object_key must be a relative, traversal-free path")
        if not re.fullmatch(r"[0-9a-f]{64}", self.content_sha256):
            raise ValueError("content_sha256 must be a lowercase SHA-256 digest")
        if self.byte_size < 0:
            raise ValueError("byte_size must be non-negative")
        if not self.media_type or not self.provider_version:
            raise ValueError("media_type and provider_version are mandatory")
        if not self.immutable:
            raise ValueError("raw manifests are immutable")


@dataclass(frozen=True, slots=True)
class ComplianceProfile:
    """Executable view of a dataset's usage rights, computed at gate time.

    ``ingest_allowed`` is derived per-data but is the single boolean that
    answers "may a byte from this dataset land" (RISK-002). ``blockers`` are
    the conditions that must change; ``restrictions`` are the non-blocking
    obligations/warnings a downstream consumer must respect or confirm.
    """

    dataset_id: DatasetId
    dataset_name: str
    purpose: DataUsePurpose
    provider_name: str
    provider_kind: ProviderKind
    provider_verification: VerificationStatus
    license_code: str
    license_name: str
    license_family: LicenseFamily
    ingest_allowed: bool
    attribution: str
    attribution_required: bool
    commercial_allowed: bool | None
    redistribution_allowed: bool | None
    share_alike: bool | None
    ai_training_allowed: bool | None
    open_definition_conformant: bool | None
    export_allowed: bool
    blockers: tuple[str, ...]
    restrictions: tuple[str, ...]


def _has_recorded_obligations(license_obj: License) -> bool:
    return any(
        value is not None
        for value in (
            license_obj.attribution_required,
            license_obj.commercial_allowed,
            license_obj.redistribution_allowed,
            license_obj.share_alike,
            license_obj.ai_training_allowed,
        )
    )


def build_compliance_profile(
    *,
    license_obj: License,
    provider: Provider,
    dataset: Dataset,
    purpose: DataUsePurpose = DataUsePurpose.INGEST,
) -> ComplianceProfile:
    """Compute the compliance profile for a dataset at *this moment* in time.

    The profile is recomputed on every call from the live ledger rows, so a
    license/provider is revoked, a future gate reflects it immediately —
    nothing is cached at registration time.
    """
    blockers: list[str] = []
    restrictions: list[str] = []

    if provider.verification is VerificationStatus.BLOCKED:
        blockers.append(f"provider '{provider.name}' is blocked")
    elif provider.verification is not VerificationStatus.VERIFIED:
        blockers.append(f"provider '{provider.name}' is unverified")

    if dataset.status is DatasetStatus.BLOCKED:
        blockers.append(f"dataset '{dataset.name}' is blocked")
    elif dataset.status is not DatasetStatus.VERIFIED:
        blockers.append(f"dataset '{dataset.name}' is not verified")

    if not dataset.attribution or not dataset.attribution.strip():
        blockers.append(f"dataset '{dataset.name}' has no attribution")

    if not _has_recorded_obligations(license_obj):
        blockers.append(f"license '{license_obj.code}' has no recorded obligations")

    permitted_keys = {
        DataUsePurpose.INGEST: ("ingest",),
        DataUsePurpose.DERIVE: ("derive", "product_derived_metrics"),
        DataUsePurpose.COMMERCIAL_PRODUCT: ("commercial_product", "product_derived_metrics"),
        DataUsePurpose.MODEL_TRAINING: ("model_training", "ai_training"),
        DataUsePurpose.EXPORT: ("export", "redistribution"),
        DataUsePurpose.REDISTRIBUTION: ("redistribution", "export"),
    }[purpose]
    recorded_permission = next(
        (dataset.permitted_uses[key] for key in permitted_keys if key in dataset.permitted_uses),
        None,
    )
    if recorded_permission is False:
        blockers.append(f"dataset '{dataset.name}' does not permit purpose '{purpose.value}'")
    elif recorded_permission is not None and not isinstance(recorded_permission, bool):
        blockers.append(
            f"dataset '{dataset.name}' has an invalid permission for purpose '{purpose.value}'"
        )

    if purpose is DataUsePurpose.COMMERCIAL_PRODUCT and license_obj.commercial_allowed is not True:
        blockers.append(f"license '{license_obj.code}' does not authorize commercial product use")
    if purpose is DataUsePurpose.MODEL_TRAINING and license_obj.ai_training_allowed is not True:
        blockers.append(f"license '{license_obj.code}' does not authorize model training")
    if purpose in (DataUsePurpose.EXPORT, DataUsePurpose.REDISTRIBUTION) and (
        license_obj.redistribution_allowed is not True
    ):
        blockers.append(f"license '{license_obj.code}' does not authorize redistribution")

    if license_obj.attribution_required:
        restrictions.append("attribution to the data source is required")
    elif license_obj.attribution_required is None:
        restrictions.append("attribution requirement unknown — verify before distributing")

    if license_obj.commercial_allowed is False:
        restrictions.append("commercial use is not permitted")
    elif license_obj.commercial_allowed is None:
        restrictions.append("commercial-use rights unknown — verify before commercial use")

    if license_obj.share_alike is True:
        restrictions.append("redistributed derivatives must be shared under the same license")
    elif license_obj.share_alike is None:
        restrictions.append("share-alike obligation unknown")

    if license_obj.ai_training_allowed is False:
        restrictions.append("training models on this dataset is not permitted")
    elif license_obj.ai_training_allowed is None:
        restrictions.append("model-training use unknown — verify before training (FAZ 083)")

    export_allowed = True
    if license_obj.redistribution_allowed is False:
        export_allowed = False
        restrictions.append("export/redistribution is not permitted")
    elif license_obj.redistribution_allowed is None:
        export_allowed = False
        restrictions.append("export/redistribution rights unknown — export is blocked")

    if dataset.export_restrictions.get("redistribution") == "prohibited":
        export_allowed = False
        restrictions.append("dataset terms prohibit export/redistribution")
        if purpose in (DataUsePurpose.EXPORT, DataUsePurpose.REDISTRIBUTION):
            blockers.append(f"dataset '{dataset.name}' prohibits export/redistribution")

    territory = dataset.export_restrictions.get("territory")
    if territory:
        restrictions.append(f"territory restriction: {territory}")

    return ComplianceProfile(
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        purpose=purpose,
        provider_name=provider.name,
        provider_kind=provider.kind,
        provider_verification=provider.verification,
        license_code=license_obj.code,
        license_name=license_obj.name,
        license_family=license_obj.family,
        ingest_allowed=not blockers,
        attribution=dataset.attribution,
        attribution_required=license_obj.attribution_required is True,
        commercial_allowed=license_obj.commercial_allowed,
        redistribution_allowed=license_obj.redistribution_allowed,
        share_alike=license_obj.share_alike,
        ai_training_allowed=license_obj.ai_training_allowed,
        open_definition_conformant=license_obj.open_definition_conformant,
        export_allowed=export_allowed,
        blockers=tuple(blockers),
        restrictions=tuple(restrictions),
    )
