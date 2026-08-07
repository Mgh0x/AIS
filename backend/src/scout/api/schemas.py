"""Pydantic API schemas — the transport contract.

Validation lives here at the boundary; domain invariants are enforced again
in the domain layer (defense in depth).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from scout.domain.metrics.envelope import DEFAULT_GAME_STATE_WEIGHTS

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PageResponse[ItemT](BaseModel):
    """Single paginated-response shape shared by every list endpoint.

    Was three near-identical classes (``PaginatedResponse``, unused;
    ``AuditPageResponse``; ``ProvenancePageResponse``) — FAZ 020 remediation.
    """

    total: int
    page: int
    page_size: int
    items: list[ItemT] = Field(default_factory=list)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)

    @model_validator(mode="after")
    def _valid_email_shape(self) -> LoginRequest:
        if not _EMAIL_PATTERN.fullmatch(self.email):
            raise ValueError("email must look like an email address")
        return self


class LoginUserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    roles: list[str] = Field(default_factory=list)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 — OAuth2 token *type*, not a secret
    expires_in: int
    user: LoginUserResponse


class DecisionOptionsSchema(BaseModel):
    explain_llm: bool = False
    model_version: str | None = None
    metric_version: str = Field(default="1", min_length=1, max_length=32)
    game_state_weights: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_GAME_STATE_WEIGHTS)
    )


class DecisionCreateRequest(BaseModel):
    club_id: UUID
    player_id: UUID
    role_id: UUID
    season: int = Field(ge=2000, le=2100)
    transfer_fee_minor: int | None = Field(default=None, ge=0)
    wage_weekly_minor: int | None = Field(default=None, ge=0)
    budget_limit_minor: int | None = Field(default=None, ge=0)
    constraint_version: str = Field(default="1", min_length=1, max_length=32)
    options: DecisionOptionsSchema = Field(default_factory=DecisionOptionsSchema)

    @model_validator(mode="after")
    def _distinct_ids(self) -> DecisionCreateRequest:
        if self.club_id == self.player_id:
            raise ValueError("club_id and player_id must differ")
        return self


class EvidenceResponse(BaseModel):
    metric_key: str
    value: float
    per90: float
    percentile: float
    game_state: str
    opponent_quality_index: float
    league_strength_index: float
    reliability: float
    feature_importance: float
    explanation: str
    source: str
    version: str
    data_quality: str


class DecisionResponse(BaseModel):
    id: UUID
    verdict: str
    score: float
    probability: float
    confidence: float
    ci_low: float
    ci_high: float
    rules_component: float
    model_component: float
    model_version: str
    training_version: str
    model_registry_id: UUID | None = None
    data_quality: str
    rationale: str | None = None
    created_at: datetime
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    transfer_fee_minor: int | None = None
    wage_weekly_minor: int | None = None
    budget_limit_minor: int | None = None
    constraint_version: str = "1"


class PlayerResponse(BaseModel):
    id: UUID
    full_name: str
    birth_date: datetime
    nationality: str
    preferred_foot: str
    position: str
    market_value_minor: int | None = None
    contract_until: datetime | None = None
    status: str


class RoleRequirementResponse(BaseModel):
    metric_key: str
    weight: float
    direction: str
    target: float
    semantics: str


class RoleResponse(BaseModel):
    id: UUID
    name: str
    category: str
    formation_context: str
    description: str
    version: str
    requirements: list[RoleRequirementResponse] = Field(default_factory=list)


class ModelResponse(BaseModel):
    model_name: str
    model_version: str
    training_version: str
    status: str
    artifact_uri: str


class MetricResponse(BaseModel):
    metric_key: str
    value: float
    per90: float
    minutes: int
    samples: int
    game_state: str
    opponent_quality_index: float
    league_strength_index: float
    reliability: float
    confidence: float
    ci_low: float
    ci_high: float
    data_quality: str


class AuditEventResponse(BaseModel):
    id: UUID
    actor: str
    action: str
    entity_type: str
    entity_id: UUID | None = None
    before: dict[str, object] | None = None
    after: dict[str, object] | None = None
    prev_hash: str | None = None
    event_hash: str
    created_at: datetime



class LicenseCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    family: Literal[
        "creative-commons",
        "open-data-commons",
        "public-domain",
        "commercial",
        "custom",
        "unknown",
    ]
    attribution_required: bool | None = None
    commercial_allowed: bool | None = None
    redistribution_allowed: bool | None = None
    share_alike: bool | None = None
    ai_training_allowed: bool | None = None
    open_definition_conformant: bool | None = None
    url: str = Field(min_length=1, max_length=512)
    notes: str = Field(default="", max_length=4000)


class LicenseResponse(BaseModel):
    id: UUID
    code: str
    name: str
    family: str
    attribution_required: bool | None
    commercial_allowed: bool | None
    redistribution_allowed: bool | None
    share_alike: bool | None
    ai_training_allowed: bool | None
    open_definition_conformant: bool | None
    url: str
    notes: str
    created_at: datetime


class ProviderCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    kind: Literal["official", "commercial", "open", "aggregator", "market", "other", "unknown"]
    canonical_url: str = Field(min_length=1, max_length=512)
    contact_email: str | None = Field(default=None, max_length=254)
    notes: str = Field(default="", max_length=4000)


class ProviderResponse(BaseModel):
    id: UUID
    name: str
    kind: str
    canonical_url: str
    verification: str
    contact_email: str | None = None
    verified_at: datetime | None = None
    verification_ref: str
    notes: str
    created_at: datetime


class DatasetCreateRequest(BaseModel):
    provider_id: UUID
    license_id: UUID
    name: str = Field(min_length=1, max_length=128)
    coverage: str = Field(min_length=1, max_length=255)
    attribution: str = Field(min_length=1, max_length=512)
    permitted_uses: dict[str, object] = Field(default_factory=dict)
    export_restrictions: dict[str, object] = Field(default_factory=dict)
    notes: str = Field(default="", max_length=4000)


class DatasetResponse(BaseModel):
    id: UUID
    provider_id: UUID
    license_id: UUID
    name: str
    coverage: str
    attribution: str
    permitted_uses: dict[str, object]
    export_restrictions: dict[str, object]
    status: str
    verified_at: datetime | None = None
    verification_ref: str
    notes: str
    created_at: datetime


class VerifyRequest(BaseModel):
    verification_ref: str = Field(min_length=1, max_length=255)
    notes: str = Field(default="", max_length=4000)


class LineageCreateRequest(BaseModel):
    dataset_id: UUID
    artifact_type: Literal["raw", "event", "tracking", "derived", "market"]
    artifact_ref: str = Field(min_length=1, max_length=255)


class LineageLinkResponse(BaseModel):
    id: UUID
    dataset_id: UUID
    artifact_type: str
    artifact_ref: str
    created_by: str
    created_at: datetime


class ComplianceProfileResponse(BaseModel):
    dataset_id: UUID
    dataset_name: str
    purpose: str
    provider_name: str
    provider_kind: str
    provider_verification: str
    license_code: str
    license_name: str
    license_family: str
    ingest_allowed: bool
    attribution: str
    attribution_required: bool
    commercial_allowed: bool | None
    redistribution_allowed: bool | None
    share_alike: bool | None
    ai_training_allowed: bool | None
    open_definition_conformant: bool | None
    export_allowed: bool
    blockers: list[str] = Field(default_factory=list)
    restrictions: list[str] = Field(default_factory=list)



VerdictParam = Literal["RECOMMENDED", "MONITOR", "AVOID", "INSUFFICIENT_DATA"]
