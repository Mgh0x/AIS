"""Data Provenance & Licensing endpoints (FAZ 019).

The registry is the mandatory pre-condition for any provider adapter
(RISK-002): read routes expose the ledger and the computed compliance profile
for a dataset; write routes are admin-only and every write is audited into the
FAZ 015 trail. The executable gate itself lives in the service
(``assert_ingest_allowed``) — adapters call it in code (FAZ 022+), while the
GET compliance endpoint is the human/audit view of the same computation.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from scout.api.deps import (
    CurrentUser,
    RootDep,
    SessionDep,
    TenantContextDep,
    require_any_role,
)
from scout.api.schemas import (
    ComplianceProfileResponse,
    DatasetCreateRequest,
    DatasetResponse,
    LicenseCreateRequest,
    LicenseResponse,
    LineageCreateRequest,
    LineageLinkResponse,
    PageResponse,
    ProviderCreateRequest,
    ProviderResponse,
    VerifyRequest,
)
from scout.common.errors import ConflictError, NotFoundError
from scout.domain.provenance import (
    ArtifactType,
    ComplianceProfile,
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
from scout.features.auth.roles import ROLE_PLATFORM_ADMIN
from scout.shared import DatasetId, LicenseId, ProviderId, TenantId

router = APIRouter(prefix="/provenance", tags=["provenance"])

_ACTION_CREATE = "provenance.{}.create"
_ACTION_VERIFY = "provenance.{}.verify"


def _to_license_response(license_obj: License) -> LicenseResponse:
    return LicenseResponse(
        id=license_obj.id.value,
        code=license_obj.code,
        name=license_obj.name,
        family=license_obj.family.value,
        attribution_required=license_obj.attribution_required,
        commercial_allowed=license_obj.commercial_allowed,
        redistribution_allowed=license_obj.redistribution_allowed,
        share_alike=license_obj.share_alike,
        ai_training_allowed=license_obj.ai_training_allowed,
        open_definition_conformant=license_obj.open_definition_conformant,
        url=license_obj.url,
        notes=license_obj.notes,
        created_at=license_obj.created_at,
    )


def _to_provider_response(provider: Provider) -> ProviderResponse:
    return ProviderResponse(
        id=provider.id.value,
        name=provider.name,
        kind=provider.kind.value,
        canonical_url=provider.canonical_url,
        verification=provider.verification.value,
        contact_email=provider.contact_email,
        verified_at=provider.verified_at,
        verification_ref=provider.verification_ref,
        notes=provider.notes,
        created_at=provider.created_at,
    )


def _to_dataset_response(dataset: Dataset) -> DatasetResponse:
    return DatasetResponse(
        id=dataset.id.value,
        provider_id=dataset.provider_id.value,
        license_id=dataset.license_id.value,
        name=dataset.name,
        coverage=dataset.coverage,
        attribution=dataset.attribution,
        permitted_uses=dataset.permitted_uses,
        export_restrictions=dataset.export_restrictions,
        status=dataset.status.value,
        verified_at=dataset.verified_at,
        verification_ref=dataset.verification_ref,
        notes=dataset.notes,
        created_at=dataset.created_at,
    )


def _to_lineage_response(link: LineageLink) -> LineageLinkResponse:
    return LineageLinkResponse(
        id=link.id.value,
        dataset_id=link.dataset_id.value,
        artifact_type=link.artifact_type.value,
        artifact_ref=link.artifact_ref,
        created_by=link.created_by,
        created_at=link.created_at,
    )


def _to_compliance_response(profile: ComplianceProfile) -> ComplianceProfileResponse:
    return ComplianceProfileResponse(
        dataset_id=profile.dataset_id.value,
        dataset_name=profile.dataset_name,
        purpose=profile.purpose.value,
        provider_name=profile.provider_name,
        provider_kind=profile.provider_kind.value,
        provider_verification=profile.provider_verification.value,
        license_code=profile.license_code,
        license_name=profile.license_name,
        license_family=profile.license_family.value,
        ingest_allowed=profile.ingest_allowed,
        attribution=profile.attribution,
        attribution_required=profile.attribution_required,
        commercial_allowed=profile.commercial_allowed,
        redistribution_allowed=profile.redistribution_allowed,
        share_alike=profile.share_alike,
        ai_training_allowed=profile.ai_training_allowed,
        open_definition_conformant=profile.open_definition_conformant,
        export_allowed=profile.export_allowed,
        blockers=list(profile.blockers),
        restrictions=list(profile.restrictions),
    )


# ---------------------------------------------------------------- read-only


@router.get("/licenses", response_model=PageResponse[LicenseResponse])
async def list_licenses(
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    root: RootDep,
    session: SessionDep,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse[LicenseResponse]:
    page = await root.provenance(session).list_licenses(limit=limit, offset=offset)
    return PageResponse[LicenseResponse](
        total=page.total,
        page=page.page,
        page_size=page.page_size,
        items=[_to_license_response(item) for item in page.items],
    )


@router.get("/providers", response_model=PageResponse[ProviderResponse])
async def list_providers(
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    root: RootDep,
    session: SessionDep,
    verification: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse[ProviderResponse]:
    status_filter = None
    if verification is not None:
        status_filter = VerificationStatus(verification)
    page = await root.provenance(session).list_providers(
        verification=status_filter, limit=limit, offset=offset
    )
    return PageResponse[ProviderResponse](
        total=page.total,
        page=page.page,
        page_size=page.page_size,
        items=[_to_provider_response(item) for item in page.items],
    )


@router.get("/datasets", response_model=PageResponse[DatasetResponse])
async def list_datasets(
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    root: RootDep,
    session: SessionDep,
    status_value: str | None = Query(default=None, alias="status", max_length=16),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse[DatasetResponse]:
    status_filter = None
    if status_value is not None:
        status_filter = DatasetStatus(status_value)
    page = await root.provenance(session).list_datasets(
        status=status_filter, limit=limit, offset=offset
    )
    return PageResponse[DatasetResponse](
        total=page.total,
        page=page.page,
        page_size=page.page_size,
        items=[_to_dataset_response(item) for item in page.items],
    )


@router.get("/lineage", response_model=PageResponse[LineageLinkResponse])
async def list_lineage(
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    root: RootDep,
    session: SessionDep,
    dataset_id: Annotated[UUID | None, Query()] = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse[LineageLinkResponse]:
    page = await root.provenance(session).list_lineage(
        dataset_id=DatasetId(dataset_id) if dataset_id is not None else None,
        limit=limit,
        offset=offset,
    )
    return PageResponse[LineageLinkResponse](
        total=page.total,
        page=page.page,
        page_size=page.page_size,
        items=[_to_lineage_response(item) for item in page.items],
    )


@router.get("/datasets/{dataset_id}/compliance", response_model=ComplianceProfileResponse)
async def get_compliance(
    dataset_id: UUID,
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    root: RootDep,
    session: SessionDep,
    purpose: Annotated[DataUsePurpose, Query()] = DataUsePurpose.INGEST,
) -> ComplianceProfileResponse:
    try:
        profile = await root.provenance(session).compliance(DatasetId(dataset_id), purpose=purpose)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DATASET_NOT_FOUND", "detail": str(exc.detail)},
        ) from None
    return _to_compliance_response(profile)


# ------------------------------------------------------------------- writes


@router.post("/licenses", response_model=LicenseResponse, status_code=status.HTTP_201_CREATED)
async def create_license(
    body: LicenseCreateRequest,
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
) -> LicenseResponse:
    service = root.provenance(session)
    try:
        license_obj = await service.register_license(
            code=body.code,
            name=body.name,
            family=LicenseFamily(body.family),
            attribution_required=body.attribution_required,
            commercial_allowed=body.commercial_allowed,
            redistribution_allowed=body.redistribution_allowed,
            share_alike=body.share_alike,
            ai_training_allowed=body.ai_training_allowed,
            open_definition_conformant=body.open_definition_conformant,
            url=body.url,
            notes=body.notes,
        )
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "LICENSE_CONFLICT", "detail": str(exc.detail)},
        ) from None
    await root.audit(session).record(
        tenant_id=TenantId(tenant.tenant_id),
        actor=user.subject,
        action=_ACTION_CREATE.format("license"),
        entity_type="license",
        entity_id=license_obj.id.value,
        after={"code": license_obj.code, "family": license_obj.family.value},
    )
    return _to_license_response(license_obj)


@router.post("/providers", response_model=ProviderResponse, status_code=status.HTTP_201_CREATED)
async def create_provider(
    body: ProviderCreateRequest,
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
) -> ProviderResponse:
    service = root.provenance(session)
    try:
        provider = await service.register_provider(
            name=body.name,
            kind=ProviderKind(body.kind),
            canonical_url=body.canonical_url,
            contact_email=body.contact_email,
            notes=body.notes,
        )
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PROVIDER_CONFLICT", "detail": str(exc.detail)},
        ) from None
    await root.audit(session).record(
        tenant_id=TenantId(tenant.tenant_id),
        actor=user.subject,
        action=_ACTION_CREATE.format("provider"),
        entity_type="provider",
        entity_id=provider.id.value,
        after={"name": provider.name, "kind": provider.kind.value},
    )
    return _to_provider_response(provider)


@router.post("/datasets", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    body: DatasetCreateRequest,
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
) -> DatasetResponse:
    service = root.provenance(session)
    try:
        dataset = await service.register_dataset(
            provider_id=ProviderId(body.provider_id),
            license_id=LicenseId(body.license_id),
            name=body.name,
            coverage=body.coverage,
            attribution=body.attribution,
            permitted_uses=body.permitted_uses,
            export_restrictions=body.export_restrictions,
            notes=body.notes,
        )
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DATASET_CONFLICT", "detail": str(exc.detail)},
        ) from None
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REFERENCED_ENTITY_NOT_FOUND", "detail": str(exc.detail)},
        ) from None
    await root.audit(session).record(
        tenant_id=TenantId(tenant.tenant_id),
        actor=user.subject,
        action=_ACTION_CREATE.format("dataset"),
        entity_type="dataset",
        entity_id=dataset.id.value,
        after={"name": dataset.name, "provider_id": str(dataset.provider_id.value)},
    )
    return _to_dataset_response(dataset)


@router.post("/datasets/{dataset_id}/verify", response_model=DatasetResponse)
async def verify_dataset(
    dataset_id: UUID,
    body: VerifyRequest,
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
) -> DatasetResponse:
    service = root.provenance(session)
    try:
        dataset = await service.verify_dataset(
            DatasetId(dataset_id), verification_ref=body.verification_ref, notes=body.notes
        )
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DATASET_NOT_FOUND", "detail": str(exc.detail)},
        ) from None
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DATASET_CONFLICT", "detail": str(exc.detail)},
        ) from None
    await root.audit(session).record(
        tenant_id=TenantId(tenant.tenant_id),
        actor=user.subject,
        action=_ACTION_VERIFY.format("dataset"),
        entity_type="dataset",
        entity_id=dataset.id.value,
        after={"verification_ref": dataset.verification_ref},
    )
    return _to_dataset_response(dataset)


@router.post("/lineage", response_model=LineageLinkResponse, status_code=status.HTTP_201_CREATED)
async def create_lineage(
    body: LineageCreateRequest,
    user: Annotated[CurrentUser, Depends(require_any_role(ROLE_PLATFORM_ADMIN))],
    tenant: TenantContextDep,
    root: RootDep,
    session: SessionDep,
) -> LineageLinkResponse:
    service = root.provenance(session)
    try:
        link = await service.link_lineage(
            dataset_id=DatasetId(body.dataset_id),
            artifact_type=ArtifactType(body.artifact_type),
            artifact_ref=body.artifact_ref,
            created_by=user.subject,
        )
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DATASET_NOT_FOUND", "detail": str(exc.detail)},
        ) from None
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "LINEAGE_CONFLICT", "detail": str(exc.detail)},
        ) from None
    await root.audit(session).record(
        tenant_id=TenantId(tenant.tenant_id),
        actor=user.subject,
        action=_ACTION_CREATE.format("lineage"),
        entity_type="lineage",
        entity_id=link.id.value,
        after={"dataset_id": str(link.dataset_id.value), "artifact_ref": link.artifact_ref},
    )
    return _to_lineage_response(link)
