"""SQLAlchemy implementations of the repository ports."""

from __future__ import annotations

import builtins
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import (
    ClubRepository,
    CompetitionRepository,
    DecisionRepository,
    IdentityRepository,
    LeagueStrengthRepository,
    MetricRepository,
    ModelRecord,
    ModelRegistryRepository,
    Paged,
    PlayerRepository,
    RoleRepository,
)
from scout.application.provenance import ProvenanceRepository
from scout.domain.clubs.entities import Club, Player, PlayerStatus
from scout.domain.competitions.entities import Competition, LeagueStrength
from scout.domain.decisions.entities import (
    Decision,
    DecisionContext,
    DecisionScoreResult,
    DecisionStatus,
    EvidenceItem,
    Verdict,
)
from scout.domain.metrics.envelope import (
    ContextualMetric,
    DataQualityGrade,
    GameState,
    MetricBundle,
    PercentileAnchors,
)
from scout.domain.players.entities import (
    AliasKind,
    FieldConfidence,
    IdentityResolution,
    MembershipKind,
    PlayerAlias,
    PlayerMembership,
    ProviderIdentityMapping,
    ResolutionDecision,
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
from scout.domain.reference.entities import (
    Country,
    Federation,
    Gender,
    Position,
    PositionLine,
    PositionSide,
    ProviderName,
    ReferenceEntityType,
    Season,
    Stage,
    StageKind,
    Venue,
)
from scout.domain.roles.entities import (
    RequirementDirection,
    Role,
    RoleCategory,
    RoleRequirement,
)
from scout.infrastructure.db import models
from scout.shared import (
    AliasId,
    ClubId,
    CompetitionId,
    CountryId,
    DatasetId,
    DecisionId,
    FederationId,
    FieldConfidenceId,
    IdentityResolutionId,
    LicenseId,
    LineageId,
    MembershipId,
    PlayerId,
    PositionId,
    ProviderId,
    ProviderMappingId,
    RoleId,
    SeasonId,
    SourceVersion,
    StageId,
    TenantId,
    VenueId,
)

_ROLE_CATEGORIES = {c.value: c for c in RoleCategory}

_VERDICTS = {v.value: v for v in Verdict}
_GAME_STATES = {g.value: g for g in GameState}
_DECISION_STATUSES = {s.value: s for s in DecisionStatus}

_ALIAS_KINDS = {k.value: k for k in AliasKind}
_MEMBERSHIP_KINDS = {k.value: k for k in MembershipKind}
_RESOLUTION_DECISIONS = {d.value: d for d in ResolutionDecision}


class SQLPlayerRepository(PlayerRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, player_id: PlayerId) -> Player | None:
        row = await self._s.get(models.PlayerRow, player_id.value)
        if row is None:
            return None
        return _to_player(row)

    async def list(
        self,
        *,
        q: str | None = None,
        competition_id: CompetitionId | None = None,
        position: str | None = None,
        status: PlayerStatus | None = None,
        limit: int,
        offset: int,
    ) -> Paged[Player]:
        stmt = select(models.PlayerRow)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(
                or_(
                    models.PlayerRow.full_name.ilike(like),
                    models.PlayerRow.nationality.ilike(like),
                )
            )
        if position:
            stmt = stmt.where(models.PlayerRow.position == position)
        if status:
            stmt = stmt.where(models.PlayerRow.status == status.value)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self._s.scalar(count_stmt)) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.PlayerRow.full_name).limit(limit).offset(offset)
            )
        ).all()
        return Paged(
            items=[_to_player(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )


class SQLClubRepository(ClubRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, club_id: ClubId) -> Club | None:
        row = await self._s.get(models.ClubRow, club_id.value)
        if row is None:
            return None
        return Club(
            id=ClubId(row.id),
            name=row.name,
            short_code=row.short_code,
            country=row.country,
            competition_id=CompetitionId(row.competition_id) if row.competition_id else None,
            tactical_system=row.tactical_system,
            budget_minor=row.budget_minor,
            venue_id=VenueId(row.venue_id) if row.venue_id else None,
            country_id=CountryId(row.country_id) if row.country_id else None,
            founded_year=row.founded_year,
            is_national=row.is_national,
            source=SourceVersion(source=row.source, version=row.version),
        )


class SQLCompetitionRepository(CompetitionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, competition_id: CompetitionId) -> Competition | None:
        row = await self._s.get(models.CompetitionRow, competition_id.value)
        if row is None:
            return None
        return Competition(
            id=CompetitionId(row.id),
            name=row.name,
            country=row.country,
            tier=row.tier,
            domain=row.domain,
            federation_id=FederationId(row.federation_id) if row.federation_id else None,
            gender=Gender(row.gender),
            source=SourceVersion(source=row.source, version=row.version),
        )


class SQLLeagueStrengthRepository(LeagueStrengthRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, competition_id: CompetitionId, season: int) -> LeagueStrength | None:
        stmt = (
            select(models.LeagueStrengthRow)
            .where(
                models.LeagueStrengthRow.competition_id == competition_id.value,
                models.LeagueStrengthRow.season == season,
            )
            .order_by(models.LeagueStrengthRow.version.desc())
            .limit(1)
        )
        row = (await self._s.scalars(stmt)).first()
        if row is None:
            return None
        return LeagueStrength(
            competition_id=CompetitionId(row.competition_id),
            season=row.season,
            index=row.index,
            methodology=row.methodology,
        )


class SQLRoleRepository(RoleRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, role_id: RoleId) -> Role | None:
        row = await self._s.get(models.RoleRow, role_id.value)
        if row is None:
            return None
        req_rows = (
            await self._s.scalars(
                select(models.RoleRequirementRow).where(models.RoleRequirementRow.role_id == row.id)
            )
        ).all()
        return self._build(row, req_rows)

    async def list(self) -> list[Role]:
        rows = (await self._s.scalars(select(models.RoleRow).order_by(models.RoleRow.name))).all()
        if not rows:
            return []
        # Batch-load every role's requirements in one query instead of one
        # query per role (previously N+1 on every role listing).
        req_rows = (
            await self._s.scalars(
                select(models.RoleRequirementRow).where(
                    models.RoleRequirementRow.role_id.in_([r.id for r in rows])
                )
            )
        ).all()
        by_role: dict[uuid.UUID, list[models.RoleRequirementRow]] = defaultdict(list)
        for r in req_rows:
            by_role[r.role_id].append(r)
        return [self._build(row, by_role.get(row.id, [])) for row in rows]

    def _build(
        self, row: models.RoleRow, req_rows: Sequence[models.RoleRequirementRow]
    ) -> Role:
        return Role(
            id=RoleId(row.id),
            name=row.name,
            category=_ROLE_CATEGORIES[row.category],
            formation_context=row.formation_context,
            description=row.description,
            requirements=[
                RoleRequirement(
                    metric_key=r.metric_key,
                    weight=r.weight,
                    direction=RequirementDirection(r.direction),
                    target=r.target,
                    semantics=r.semantics,
                )
                for r in req_rows
            ],
            version=row.version,
        )


class SQLMetricRepository(MetricRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def load_bundle(
        self,
        player_id: PlayerId,
        season: int,
        competition_id: CompetitionId | None = None,
        metric_version: str = "1",
    ) -> MetricBundle:
        conditions = [
            models.PlayerSeasonMetricRow.player_id == player_id.value,
            models.PlayerSeasonMetricRow.season == season,
            models.PlayerSeasonMetricRow.version == metric_version,
        ]
        if competition_id is not None:
            conditions.append(models.PlayerSeasonMetricRow.competition_id == competition_id.value)
        stmt = select(models.PlayerSeasonMetricRow).where(*conditions)
        rows = (await self._s.scalars(stmt)).all()
        anchors = await self._anchors()
        metrics = [_to_contextual_metric(r) for r in rows]
        return MetricBundle(player_id=player_id, season=season, metrics=metrics, anchors=anchors)

    async def _anchors(self) -> dict[str, PercentileAnchors]:
        defs = (await self._s.scalars(select(models.MetricDefinitionRow))).all()
        out: dict[str, PercentileAnchors] = {}
        for d in defs:
            if not d.anchors:
                continue
            raw_points = d.anchors.get("points")
            if not isinstance(raw_points, list):
                continue
            points: list[tuple[float, float]] = []
            for item in raw_points:
                if not isinstance(item, (list, tuple)) or len(item) < 2:
                    continue
                q, v = item[0], item[1]
                if isinstance(q, (int, float, str)) and isinstance(v, (int, float, str)):
                    points.append((float(q), float(v)))
            if not points:
                continue
            out[d.metric_key] = PercentileAnchors(
                metric_key=d.metric_key,
                points=tuple(points),
            )
        return out


class SQLDecisionRepository(DecisionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def save(self, decision: Decision) -> None:
        if decision.tenant_id is None:
            raise ValueError("decision tenant_id is mandatory")
        r = decision.result
        row = models.DecisionRow(
            id=decision.id.value,
            tenant_id=str(decision.tenant_id.value),
            club_id=decision.club_id.value,
            player_id=decision.player_id.value,
            role_id=decision.role_id.value,
            model_registry_id=r.model_registry_id,
            transfer_fee_minor=decision.context.transfer_fee_minor,
            wage_weekly_minor=decision.context.wage_weekly_minor,
            budget_limit_minor=decision.context.budget_limit_minor,
            constraint_version=decision.context.constraint_version,
            idempotency_key=decision.idempotency_key,
            verdict=r.verdict.value,
            score=r.score,
            probability=r.probability,
            confidence=r.confidence,
            ci_low=r.ci_low,
            ci_high=r.ci_high,
            rules_component=r.rules_component,
            model_component=r.model_component,
            model_version=r.model_version,
            training_version=r.training_version,
            data_quality=r.data_quality,
            rationale=r.rationale,
            created_by=decision.created_by,
            status=decision.status.value,
            created_at=decision.created_at,
            source=decision.source,
            version=decision.version,
        )
        self._s.add(row)
        await self._s.flush()
        for ev in r.evidence:
            self._s.add(
                models.DecisionEvidenceRow(
                    decision_id=row.id,
                    metric_key=ev.metric_key,
                    value=ev.value,
                    per90=ev.per90,
                    percentile=ev.percentile,
                    game_state=ev.game_state,
                    opponent_quality_index=ev.opponent_quality_index,
                    league_strength_index=ev.league_strength_index,
                    reliability=ev.reliability,
                    feature_importance=ev.feature_importance,
                    explanation=ev.explanation,
                    source=ev.source,
                    version=ev.version,
                    data_quality=ev.data_quality,
                )
            )

    async def get(self, decision_id: DecisionId, *, tenant_id: TenantId) -> Decision | None:
        row = await self._s.get(models.DecisionRow, decision_id.value)
        if row is None or row.tenant_id != str(tenant_id.value):
            return None
        evidence = await self._load_evidence(row.id)
        return _to_decision(row, evidence)

    async def get_by_idempotency_key(self, key: str, *, tenant_id: TenantId) -> Decision | None:
        row = (
            await self._s.scalars(
                select(models.DecisionRow).where(
                    models.DecisionRow.tenant_id == str(tenant_id.value),
                    models.DecisionRow.idempotency_key == key,
                )
            )
        ).first()
        if row is None:
            return None
        return _to_decision(row, await self._load_evidence(row.id))

    async def list(
        self,
        *,
        tenant_id: TenantId,
        club_id: ClubId | None = None,
        player_id: PlayerId | None = None,
        role_id: RoleId | None = None,
        model_version: str | None = None,
        verdict: str | None = None,
        limit: int,
        offset: int,
    ) -> Paged[Decision]:
        stmt = select(models.DecisionRow).where(
            models.DecisionRow.tenant_id == str(tenant_id.value)
        )
        if club_id is not None:
            stmt = stmt.where(models.DecisionRow.club_id == club_id.value)
        if player_id is not None:
            stmt = stmt.where(models.DecisionRow.player_id == player_id.value)
        if role_id is not None:
            stmt = stmt.where(models.DecisionRow.role_id == role_id.value)
        if model_version is not None:
            stmt = stmt.where(models.DecisionRow.model_version == model_version)
        if verdict is not None:
            stmt = stmt.where(models.DecisionRow.verdict == verdict)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self._s.scalar(count_stmt)) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.DecisionRow.created_at.desc()).limit(limit).offset(offset)
            )
        ).all()
        # Batch-load evidence for the whole page in one query instead of one
        # query per decision (previously N+1 on every decision listing).
        evidence_by_decision: dict[uuid.UUID, builtins.list[EvidenceItem]] = defaultdict(list)
        if rows:
            ev_rows = (
                await self._s.scalars(
                    select(models.DecisionEvidenceRow)
                    .where(models.DecisionEvidenceRow.decision_id.in_([row.id for row in rows]))
                    .order_by(models.DecisionEvidenceRow.feature_importance.desc())
                )
            ).all()
            for e in ev_rows:
                evidence_by_decision[e.decision_id].append(_to_evidence_item(e))
        items = [_to_decision(row, evidence_by_decision.get(row.id, [])) for row in rows]
        return Paged(
            items=items,
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    async def _load_evidence(self, decision_id: uuid.UUID) -> builtins.list[EvidenceItem]:
        ev_rows = (
            await self._s.scalars(
                select(models.DecisionEvidenceRow)
                .where(models.DecisionEvidenceRow.decision_id == decision_id)
                .order_by(models.DecisionEvidenceRow.feature_importance.desc())
            )
        ).all()
        return [_to_evidence_item(e) for e in ev_rows]


class SQLModelRegistryRepository(ModelRegistryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_active(
        self, model_name: str, model_version: str | None = None
    ) -> ModelRecord | None:
        stmt = (
            select(models.ModelRegistryRow)
            .where(
                models.ModelRegistryRow.model_name == model_name,
                models.ModelRegistryRow.status == "active",
            )
            .order_by(models.ModelRegistryRow.created_at.desc())
        )
        if model_version is not None:
            stmt = stmt.where(models.ModelRegistryRow.model_version == model_version)
        rows = (await self._s.scalars(stmt)).all()
        if len(rows) > 1:
            raise RuntimeError(f"multiple active models registered for '{model_name}'")
        if not rows:
            return None
        row = rows[0]
        return ModelRecord(
            model_name=row.model_name,
            model_version=row.model_version,
            training_version=row.training_version,
            status=row.status,
            params=row.params or {},
            metrics_snapshot={
                k: float(v)
                for k, v in (row.metrics_snapshot or {}).items()
                if isinstance(v, (int, float, str))
            },
            artifact_uri=row.artifact_uri,
            registry_id=row.id,
        )


# ---------------------------------------------------------------- provenance (FAZ 019)

_LICENSE_FAMILIES = {f.value: f for f in LicenseFamily}
_PROVIDER_KINDS = {k.value: k for k in ProviderKind}
_VERIFICATIONS = {v.value: v for v in VerificationStatus}
_DATASET_STATUSES = {s.value: s for s in DatasetStatus}
_ARTIFACT_TYPES = {a.value: a for a in ArtifactType}


class SQLProvenanceRepository(ProvenanceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    # -------------------------------------------------------------- licenses

    async def save_license(self, license_obj: License) -> None:
        src = license_obj.source
        row = await self._s.get(models.LicenseRow, license_obj.id.value)
        if row is None:
            row = models.LicenseRow(
                id=license_obj.id.value,
                source=src.source if src is not None else "registry",
                version=src.version if src is not None else "1",
            )
            self._s.add(row)
        row.code = license_obj.code
        row.name = license_obj.name
        row.family = license_obj.family.value
        row.attribution_required = license_obj.attribution_required
        row.commercial_allowed = license_obj.commercial_allowed
        row.redistribution_allowed = license_obj.redistribution_allowed
        row.share_alike = license_obj.share_alike
        row.ai_training_allowed = license_obj.ai_training_allowed
        row.open_definition_conformant = license_obj.open_definition_conformant
        row.url = license_obj.url
        row.notes = license_obj.notes
        await self._s.flush()

    async def get_license_by_id(self, license_id: LicenseId) -> License | None:
        row = await self._s.get(models.LicenseRow, license_id.value)
        return _to_license(row) if row is not None else None

    async def get_license_by_code(self, code: str) -> License | None:
        row = (
            await self._s.scalars(select(models.LicenseRow).where(models.LicenseRow.code == code))
        ).first()
        return _to_license(row) if row is not None else None

    async def list_licenses(self, *, limit: int, offset: int) -> Paged[License]:
        stmt = select(models.LicenseRow)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(stmt.order_by(models.LicenseRow.code).limit(limit).offset(offset))
        ).all()
        return Paged(
            items=[_to_license(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    # ------------------------------------------------------------- providers

    async def save_provider(self, provider: Provider) -> None:
        src = provider.source
        row = await self._s.get(models.ProviderRow, provider.id.value)
        if row is None:
            row = models.ProviderRow(
                id=provider.id.value,
                source=src.source if src is not None else "registry",
                version=src.version if src is not None else "1",
            )
            self._s.add(row)
        row.name = provider.name
        row.kind = provider.kind.value
        row.canonical_url = provider.canonical_url
        row.verification = provider.verification.value
        row.contact_email = provider.contact_email
        row.verified_at = provider.verified_at
        row.verification_ref = provider.verification_ref
        row.notes = provider.notes
        await self._s.flush()

    async def get_provider_by_id(self, provider_id: ProviderId) -> Provider | None:
        row = await self._s.get(models.ProviderRow, provider_id.value)
        return _to_provider(row) if row is not None else None

    async def get_provider_by_name(self, name: str) -> Provider | None:
        row = (
            await self._s.scalars(select(models.ProviderRow).where(models.ProviderRow.name == name))
        ).first()
        return _to_provider(row) if row is not None else None

    async def list_providers(
        self,
        *,
        verification: VerificationStatus | None,
        limit: int,
        offset: int,
    ) -> Paged[Provider]:
        stmt = select(models.ProviderRow)
        if verification is not None:
            stmt = stmt.where(models.ProviderRow.verification == verification.value)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.ProviderRow.name).limit(limit).offset(offset)
            )
        ).all()
        return Paged(
            items=[_to_provider(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    # -------------------------------------------------------------- datasets

    async def save_dataset(self, dataset: Dataset) -> None:
        src = dataset.source
        row = await self._s.get(models.DatasetRow, dataset.id.value)
        if row is None:
            row = models.DatasetRow(
                id=dataset.id.value,
                source=src.source if src is not None else "registry",
                version=src.version if src is not None else "1",
            )
            self._s.add(row)
        row.provider_id = dataset.provider_id.value
        row.license_id = dataset.license_id.value
        row.name = dataset.name
        row.coverage = dataset.coverage
        row.attribution = dataset.attribution
        row.permitted_uses = dataset.permitted_uses
        row.export_restrictions = dataset.export_restrictions
        row.status = dataset.status.value
        row.verified_at = dataset.verified_at
        row.verification_ref = dataset.verification_ref
        row.notes = dataset.notes
        await self._s.flush()

    async def get_dataset_by_id(self, dataset_id: DatasetId) -> Dataset | None:
        row = await self._s.get(models.DatasetRow, dataset_id.value)
        return _to_dataset(row) if row is not None else None

    async def get_dataset_by_name(self, name: str) -> Dataset | None:
        row = (
            await self._s.scalars(select(models.DatasetRow).where(models.DatasetRow.name == name))
        ).first()
        return _to_dataset(row) if row is not None else None

    async def list_datasets(
        self,
        *,
        status: DatasetStatus | None,
        limit: int,
        offset: int,
    ) -> Paged[Dataset]:
        stmt = select(models.DatasetRow)
        if status is not None:
            stmt = stmt.where(models.DatasetRow.status == status.value)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(stmt.order_by(models.DatasetRow.name).limit(limit).offset(offset))
        ).all()
        return Paged(
            items=[_to_dataset(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )

    # --------------------------------------------------------------- lineage

    async def save_lineage(self, link: LineageLink) -> None:
        row = await self._s.get(models.LineageRow, link.id.value)
        if row is None:
            row = models.LineageRow(
                id=link.id.value,
                source="registry",
                version="1",
            )
            self._s.add(row)
        row.dataset_id = link.dataset_id.value
        row.artifact_type = link.artifact_type.value
        row.artifact_ref = link.artifact_ref
        row.created_by = link.created_by
        await self._s.flush()

    async def save_raw_manifest(self, manifest: RawManifest) -> None:
        row = await self._s.get(models.RawManifestRow, manifest.id.value)
        if row is not None:
            raise ValueError("raw manifests are immutable")
        row = models.RawManifestRow(
            id=manifest.id.value,
            dataset_id=manifest.dataset_id.value,
            object_key=manifest.object_key,
            content_sha256=manifest.content_sha256,
            byte_size=manifest.byte_size,
            media_type=manifest.media_type,
            acquired_at=manifest.acquired_at,
            provider_version=manifest.provider_version,
            purpose=manifest.purpose.value,
            immutable=True,
            source=manifest.source.source if manifest.source else "raw-manifest",
            version=manifest.source.version if manifest.source else "1",
        )
        self._s.add(row)
        await self._s.flush()

    async def get_raw_manifest_by_key(self, object_key: str) -> RawManifest | None:
        row = (
            await self._s.scalars(
                select(models.RawManifestRow).where(models.RawManifestRow.object_key == object_key)
            )
        ).first()
        return _to_raw_manifest(row) if row is not None else None

    async def get_lineage_by_ref(
        self, artifact_type: ArtifactType, artifact_ref: str
    ) -> LineageLink | None:
        row = (
            await self._s.scalars(
                select(models.LineageRow).where(
                    models.LineageRow.artifact_type == artifact_type.value,
                    models.LineageRow.artifact_ref == artifact_ref,
                )
            )
        ).first()
        return _to_lineage(row) if row is not None else None

    async def list_lineage(
        self,
        *,
        dataset_id: DatasetId | None,
        limit: int,
        offset: int,
    ) -> Paged[LineageLink]:
        stmt = select(models.LineageRow)
        if dataset_id is not None:
            stmt = stmt.where(models.LineageRow.dataset_id == dataset_id.value)
        total = (await self._s.scalar(select(func.count()).select_from(stmt.subquery()))) or 0
        rows = (
            await self._s.scalars(
                stmt.order_by(models.LineageRow.created_at.desc()).limit(limit).offset(offset)
            )
        ).all()
        return Paged(
            items=[_to_lineage(r) for r in rows],
            total=total,
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )


# ---------------------------------------------------------------- reference data (FAZ 017)

_POSITION_LINES = {p.value: p for p in PositionLine}
_POSITION_SIDES = {s.value: s for s in PositionSide}
_STAGE_KINDS = {k.value: k for k in StageKind}
_ENTITY_TYPES = {e.value: e for e in ReferenceEntityType}
_PROVIDER_NAMES = {p.value: p for p in ProviderName}


class SQLReferenceDataRepository:
    """FAZ 017 reference-universe reads: federations, countries, positions,
    venues, seasons, stages and provider-id mappings."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    # ------------------------------------------------------------- federations

    async def get_federation(self, federation_id: FederationId) -> Federation | None:
        row = await self._s.get(models.FederationRow, federation_id.value)
        return _to_federation(row) if row is not None else None

    async def list_federations(self) -> list[Federation]:
        rows = (
            await self._s.scalars(select(models.FederationRow).order_by(models.FederationRow.code))
        ).all()
        return [_to_federation(r) for r in rows]

    # ---------------------------------------------------------------- countries

    async def get_country(self, country_id: CountryId) -> Country | None:
        row = await self._s.get(models.CountryRow, country_id.value)
        return _to_country(row) if row is not None else None

    async def list_countries(self) -> list[Country]:
        rows = (
            await self._s.scalars(select(models.CountryRow).order_by(models.CountryRow.code))
        ).all()
        return [_to_country(r) for r in rows]

    # --------------------------------------------------------------- positions

    async def list_positions(self) -> list[Position]:
        rows = (
            await self._s.scalars(select(models.PositionRow).order_by(models.PositionRow.code))
        ).all()
        return [_to_position(r) for r in rows]

    async def get_position(self, position_id: PositionId) -> Position | None:
        row = await self._s.get(models.PositionRow, position_id.value)
        return _to_position(row) if row is not None else None

    # ------------------------------------------------------------------ venues

    async def list_venues(self) -> list[Venue]:
        rows = (await self._s.scalars(select(models.VenueRow).order_by(models.VenueRow.name))).all()
        return [_to_venue(r) for r in rows]

    # ----------------------------------------------------------- seasons/stages

    async def list_seasons(self, competition_id: CompetitionId | None = None) -> list[Season]:
        stmt = select(models.SeasonRow)
        if competition_id is not None:
            stmt = stmt.where(models.SeasonRow.competition_id == competition_id.value)
        rows = (await self._s.scalars(stmt.order_by(models.SeasonRow.season_year.desc()))).all()
        return [_to_season(r) for r in rows]

    async def list_stages(self, season_id: SeasonId) -> list[Stage]:
        rows = (
            await self._s.scalars(
                select(models.StageRow)
                .where(models.StageRow.season_id == season_id.value)
                .order_by(models.StageRow.stage_order)
            )
        ).all()
        return [_to_stage(r) for r in rows]

    # ------------------------------------------------------------ provider ids

    async def get_provider_key(
        self,
        entity_type: ReferenceEntityType,
        entity_id: uuid.UUID,
        provider: ProviderName,
    ) -> str | None:
        row = (
            await self._s.scalars(
                select(models.ProviderIdRow).where(
                    models.ProviderIdRow.entity_type == entity_type.value,
                    models.ProviderIdRow.entity_id == entity_id,
                    models.ProviderIdRow.provider == provider.value,
                )
            )
        ).first()
        return row.provider_key if row is not None else None

    async def resolve_entity_by_provider_key(
        self,
        provider: ProviderName,
        entity_type: ReferenceEntityType,
        provider_key: str,
    ) -> uuid.UUID | None:
        row = (
            await self._s.scalars(
                select(models.ProviderIdRow).where(
                    models.ProviderIdRow.provider == provider.value,
                    models.ProviderIdRow.entity_type == entity_type.value,
                    models.ProviderIdRow.provider_key == provider_key,
                )
            )
        ).first()
        return row.entity_id if row is not None else None


# ---------------------------------------------------------------- helpers


def _to_player(row: models.PlayerRow) -> Player:
    return Player(
        id=PlayerId(row.id),
        full_name=row.full_name,
        birth_date=row.birth_date.date(),
        nationality=row.nationality,
        preferred_foot=row.preferred_foot,
        position=row.position,
        market_value_minor=row.market_value_minor,
        contract_until=row.contract_until.date() if row.contract_until else None,
        status=PlayerStatus(row.status),
        source=SourceVersion(source=row.source, version=row.version),
        duplicate_of=PlayerId(row.duplicate_of) if row.duplicate_of else None,
    )


def _to_contextual_metric(row: models.PlayerSeasonMetricRow) -> ContextualMetric:
    return ContextualMetric(
        metric_key=row.metric_key,
        value=row.value,
        per90=row.per90,
        minutes=row.minutes,
        samples=row.samples,
        game_state=_GAME_STATES[row.game_state],
        opponent_quality_index=row.opponent_quality_index,
        league_strength_index=row.league_strength_index,
        reliability=row.reliability,
        confidence=row.confidence,
        ci_low=max(0.0, row.per90 - row.deviation),
        ci_high=row.per90 + row.deviation,
        data_quality=DataQualityGrade(row.data_quality),
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_evidence_item(e: models.DecisionEvidenceRow) -> EvidenceItem:
    return EvidenceItem(
        metric_key=e.metric_key,
        value=e.value,
        per90=e.per90,
        percentile=e.percentile,
        game_state=e.game_state,
        opponent_quality_index=e.opponent_quality_index,
        league_strength_index=e.league_strength_index,
        reliability=e.reliability,
        feature_importance=e.feature_importance,
        explanation=e.explanation,
        source=e.source,
        version=e.version,
        data_quality=e.data_quality,
    )


def _to_decision(row: models.DecisionRow, evidence: list[EvidenceItem]) -> Decision:
    result = DecisionScoreResult(
        verdict=_VERDICTS[row.verdict],
        score=row.score,
        probability=row.probability,
        confidence=row.confidence,
        ci_low=row.ci_low,
        ci_high=row.ci_high,
        rules_component=row.rules_component,
        model_component=row.model_component,
        model_version=row.model_version,
        training_version=row.training_version,
        data_quality=row.data_quality,
        evidence=tuple(evidence),
        rationale=row.rationale,
        model_registry_id=row.model_registry_id,
    )
    return Decision(
        id=DecisionId(row.id),
        club_id=ClubId(row.club_id),
        player_id=PlayerId(row.player_id),
        role_id=RoleId(row.role_id),
        result=result,
        context=DecisionContext(
            transfer_fee_minor=row.transfer_fee_minor,
            wage_weekly_minor=row.wage_weekly_minor,
            budget_limit_minor=row.budget_limit_minor,
            constraint_version=row.constraint_version,
        ),
        idempotency_key=row.idempotency_key,
        tenant_id=TenantId(row.tenant_id),
        status=_DECISION_STATUSES[row.status],
        created_by=row.created_by,
        created_at=row.created_at,
        source=row.source,
        version=row.version,
    )


def _to_license(row: models.LicenseRow) -> License:
    return License(
        id=LicenseId(row.id),
        code=row.code,
        name=row.name,
        family=_LICENSE_FAMILIES[row.family],
        attribution_required=row.attribution_required,
        commercial_allowed=row.commercial_allowed,
        redistribution_allowed=row.redistribution_allowed,
        share_alike=row.share_alike,
        ai_training_allowed=row.ai_training_allowed,
        open_definition_conformant=row.open_definition_conformant,
        url=row.url,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )


def _to_provider(row: models.ProviderRow) -> Provider:
    return Provider(
        id=ProviderId(row.id),
        name=row.name,
        kind=_PROVIDER_KINDS[row.kind],
        canonical_url=row.canonical_url,
        verification=_VERIFICATIONS[row.verification],
        contact_email=row.contact_email,
        verified_at=row.verified_at,
        verification_ref=row.verification_ref,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )


def _to_dataset(row: models.DatasetRow) -> Dataset:
    return Dataset(
        id=DatasetId(row.id),
        provider_id=ProviderId(row.provider_id),
        license_id=LicenseId(row.license_id),
        name=row.name,
        coverage=row.coverage,
        attribution=row.attribution,
        permitted_uses=row.permitted_uses,
        export_restrictions=row.export_restrictions,
        status=_DATASET_STATUSES[row.status],
        verified_at=row.verified_at,
        verification_ref=row.verification_ref,
        notes=row.notes,
        source=SourceVersion(source=row.source, version=row.version),
        created_at=row.created_at,
    )


def _to_lineage(row: models.LineageRow) -> LineageLink:
    return LineageLink(
        id=LineageId(row.id),
        dataset_id=DatasetId(row.dataset_id),
        artifact_type=_ARTIFACT_TYPES[row.artifact_type],
        artifact_ref=row.artifact_ref,
        created_by=row.created_by,
        created_at=row.created_at,
    )


def _to_raw_manifest(row: models.RawManifestRow) -> RawManifest:
    return RawManifest(
        id=LineageId(row.id),
        dataset_id=DatasetId(row.dataset_id),
        object_key=row.object_key,
        content_sha256=row.content_sha256,
        byte_size=row.byte_size,
        media_type=row.media_type,
        acquired_at=row.acquired_at,
        provider_version=row.provider_version,
        purpose=DataUsePurpose(row.purpose),
        immutable=row.immutable,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_federation(row: models.FederationRow) -> Federation:
    return Federation(
        id=FederationId(row.id),
        code=row.code,
        name=row.name,
        kind=row.kind,  # type: ignore[arg-type]
        parent_id=FederationId(row.parent_id) if row.parent_id else None,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_country(row: models.CountryRow) -> Country:
    return Country(
        id=CountryId(row.id),
        code=row.code,
        name=row.name,
        federation_id=FederationId(row.federation_id) if row.federation_id else None,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_position(row: models.PositionRow) -> Position:
    return Position(
        id=PositionId(row.id),
        code=row.code,
        name=row.name,
        line=_POSITION_LINES[row.line],
        side=_POSITION_SIDES[row.side],
        description=row.description,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_venue(row: models.VenueRow) -> Venue:
    return Venue(
        id=VenueId(row.id),
        name=row.name,
        city=row.city,
        country_id=CountryId(row.country_id) if row.country_id else None,
        capacity=row.capacity,
        is_neutral=row.is_neutral,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_season(row: models.SeasonRow) -> Season:
    return Season(
        id=SeasonId(row.id),
        competition_id=CompetitionId(row.competition_id),
        season_year=row.season_year,
        name=row.name,
        start_date=row.start_date.date() if row.start_date else None,
        end_date=row.end_date.date() if row.end_date else None,
        source=SourceVersion(source=row.source, version=row.version),
    )


def _to_stage(row: models.StageRow) -> Stage:
    return Stage(
        id=StageId(row.id),
        season_id=SeasonId(row.season_id),
        name=row.name,
        kind=_STAGE_KINDS[row.kind],
        stage_order=row.stage_order,
        source=SourceVersion(source=row.source, version=row.version),
    )


# ---------------------------------------------------------------- player identity (FAZ 018)


class SQLPlayerIdentityRepository(IdentityRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def add_alias(self, alias: PlayerAlias) -> None:
        row = models.PlayerAliasRow(
            id=alias.id.value,
            player_id=alias.player_id.value,
            kind=alias.kind.value,
            value=alias.value,
            normalized=alias.normalized,
            source="identity",
            version="1",
        )
        self._s.add(row)

    async def list_aliases(self, player_id: PlayerId) -> list[PlayerAlias]:
        rows = (
            await self._s.scalars(
                select(models.PlayerAliasRow)
                .where(models.PlayerAliasRow.player_id == player_id.value)
                .order_by(models.PlayerAliasRow.kind)
            )
        ).all()
        return [_to_alias(r) for r in rows]

    async def add_provider_mapping(self, mapping: ProviderIdentityMapping) -> None:
        row = models.ProviderPlayerMappingRow(
            id=mapping.id.value,
            player_id=mapping.player_id.value,
            provider_key=mapping.provider_key,
            external_id=mapping.external_id,
            verified=mapping.verified,
            verified_by=mapping.verified_by,
            source="identity",
            version="1",
        )
        self._s.add(row)

    async def list_provider_mappings(self, player_id: PlayerId) -> list[ProviderIdentityMapping]:
        rows = (
            await self._s.scalars(
                select(models.ProviderPlayerMappingRow).where(
                    models.ProviderPlayerMappingRow.player_id == player_id.value
                )
            )
        ).all()
        return [_to_provider_mapping(r) for r in rows]

    async def find_conflicting_provider(
        self, provider_key: str, external_id: str
    ) -> PlayerId | None:
        row = (
            await self._s.scalars(
                select(models.ProviderPlayerMappingRow).where(
                    models.ProviderPlayerMappingRow.provider_key == provider_key,
                    models.ProviderPlayerMappingRow.external_id == external_id,
                )
            )
        ).first()
        return PlayerId(row.player_id) if row is not None else None

    async def list_all_provider_mappings(self) -> list[ProviderIdentityMapping]:
        rows = (await self._s.scalars(select(models.ProviderPlayerMappingRow))).all()
        return [_to_provider_mapping(r) for r in rows]

    async def add_membership(self, membership: PlayerMembership) -> None:
        row = models.PlayerMembershipRow(
            id=membership.id.value,
            player_id=membership.player_id.value,
            club_id=membership.club_id.value,
            start_date=datetime(
                membership.start.year, membership.start.month, membership.start.day, tzinfo=UTC
            ),
            end_date=datetime(
                membership.end.year, membership.end.month, membership.end.day, tzinfo=UTC
            )
            if membership.end
            else None,
            kind=membership.kind.value,
            source="identity",
            version="1",
        )
        self._s.add(row)

    async def list_memberships(self, player_id: PlayerId) -> list[PlayerMembership]:
        rows = (
            await self._s.scalars(
                select(models.PlayerMembershipRow)
                .where(models.PlayerMembershipRow.player_id == player_id.value)
                .order_by(models.PlayerMembershipRow.start_date)
            )
        ).all()
        return [_to_membership(r) for r in rows]

    async def list_all_memberships(self) -> list[PlayerMembership]:
        rows = (await self._s.scalars(select(models.PlayerMembershipRow))).all()
        return [_to_membership(r) for r in rows]

    async def set_field_confidence(self, record: FieldConfidence) -> None:
        existing = (
            await self._s.scalars(
                select(models.PlayerFieldConfidenceRow).where(
                    models.PlayerFieldConfidenceRow.player_id == record.player_id.value,
                    models.PlayerFieldConfidenceRow.field_name == record.field_name,
                )
            )
        ).first()
        if existing is not None:
            existing.confidence = record.confidence
            existing.note = record.note
        else:
            row = models.PlayerFieldConfidenceRow(
                id=record.id.value,
                player_id=record.player_id.value,
                field_name=record.field_name,
                confidence=record.confidence,
                note=record.note,
                source="identity",
                version="1",
            )
            self._s.add(row)

    async def list_field_confidences(self, player_id: PlayerId) -> list[FieldConfidence]:
        rows = (
            await self._s.scalars(
                select(models.PlayerFieldConfidenceRow).where(
                    models.PlayerFieldConfidenceRow.player_id == player_id.value
                )
            )
        ).all()
        return [_to_field_confidence(r) for r in rows]

    async def record_resolution(self, resolution: IdentityResolution) -> None:
        row = models.IdentityResolutionRow(
            id=resolution.id.value,
            primary_player_id=resolution.primary_player_id.value,
            secondary_player_id=resolution.secondary_player_id.value,
            decision=resolution.decision.value,
            score=resolution.score,
            method=resolution.method,
            actor=resolution.actor,
            note=resolution.note,
            source="identity",
            version="1",
        )
        self._s.add(row)

    async def list_resolutions(
        self,
        primary: PlayerId | None = None,
        secondary: PlayerId | None = None,
    ) -> list[IdentityResolution]:
        stmt = select(models.IdentityResolutionRow)
        if primary is not None:
            stmt = stmt.where(models.IdentityResolutionRow.primary_player_id == primary.value)
        if secondary is not None:
            stmt = stmt.where(models.IdentityResolutionRow.secondary_player_id == secondary.value)
        rows = (
            await self._s.scalars(stmt.order_by(models.IdentityResolutionRow.created_at.desc()))
        ).all()
        return [_to_identity_resolution(r) for r in rows]

    async def repoint_children(self, from_id: PlayerId, to_id: PlayerId) -> None:
        fid, tid = str(from_id.value), str(to_id.value)
        await self._s.execute(
            text(
                "UPDATE player_aliases SET player_id = :t WHERE player_id = :f "
                "AND NOT EXISTS (SELECT 1 FROM player_aliases a2 WHERE a2.player_id = :t "
                "AND a2.kind = player_aliases.kind AND a2.value = player_aliases.value)"
            ),
            {"f": fid, "t": tid},
        )
        await self._s.execute(
            text(
                "UPDATE provider_player_mappings SET player_id = :t WHERE player_id = :f "
                "AND NOT EXISTS ("
                "SELECT 1 FROM provider_player_mappings p2 "
                "WHERE p2.player_id = :t "
                "AND p2.provider_key = provider_player_mappings.provider_key "
                "AND p2.external_id = provider_player_mappings.external_id"
                ")"
            ),
            {"f": fid, "t": tid},
        )
        await self._s.execute(
            text(
                "UPDATE player_memberships SET player_id = :t WHERE player_id = :f "
                "AND NOT EXISTS (SELECT 1 FROM player_memberships m2 WHERE m2.player_id = :t "
                "AND m2.club_id = player_memberships.club_id "
                "AND m2.start_date = player_memberships.start_date)"
            ),
            {"f": fid, "t": tid},
        )
        await self._s.execute(
            text(
                "UPDATE player_field_confidences SET player_id = :t WHERE player_id = :f "
                "AND NOT EXISTS (SELECT 1 FROM player_field_confidences f2 "
                "WHERE f2.player_id = :t "
                "AND f2.field_name = player_field_confidences.field_name)"
            ),
            {"f": fid, "t": tid},
        )
        await self._s.execute(
            text(
                "UPDATE provider_ids SET entity_id = CAST(:t AS uuid) "
                "WHERE entity_type = 'player' AND entity_id = CAST(:f AS uuid) "
                "AND NOT EXISTS (SELECT 1 FROM provider_ids p2 "
                "WHERE p2.entity_type = 'player' AND p2.entity_id = CAST(:t AS uuid) "
                "AND p2.provider = provider_ids.provider)"
            ),
            {"f": fid, "t": tid},
        )
        await self._s.execute(
            text(
                "UPDATE player_season_metrics SET player_id = CAST(:t AS uuid) "
                "WHERE player_id = CAST(:f AS uuid) AND NOT EXISTS ("
                "SELECT 1 FROM player_season_metrics p2 WHERE p2.player_id = CAST(:t AS uuid) "
                "AND p2.metric_key = player_season_metrics.metric_key "
                "AND p2.competition_id = player_season_metrics.competition_id "
                "AND p2.season = player_season_metrics.season "
                "AND p2.game_state = player_season_metrics.game_state "
                "AND p2.version = player_season_metrics.version)"
            ),
            {"f": fid, "t": tid},
        )
        await self._s.execute(
            text(
                "UPDATE decisions SET player_id = CAST(:t AS uuid) "
                "WHERE player_id = CAST(:f AS uuid)"
            ),
            {"f": fid, "t": tid},
        )

    async def set_duplicate_of(self, player_id: PlayerId, canonical: PlayerId | None) -> None:
        if canonical is not None and canonical == player_id:
            raise ValueError("a player cannot be a duplicate of itself")
        player = await self._s.get(models.PlayerRow, player_id.value)
        if player is None:
            return
        if canonical is not None:
            current = canonical.value
            for _ in range(100):
                if current == player_id.value:
                    raise ValueError("duplicate_of cycle detected")
                row = await self._s.get(models.PlayerRow, current)
                if row is None or row.duplicate_of is None:
                    break
                current = row.duplicate_of
            else:
                raise ValueError("duplicate_of chain exceeds safety limit")
        player.duplicate_of = canonical.value if canonical else None


# ---------------------------------------------------------------- identity helpers


def _to_alias(row: models.PlayerAliasRow) -> PlayerAlias:
    return PlayerAlias(
        id=AliasId(row.id),
        player_id=PlayerId(row.player_id),
        kind=_ALIAS_KINDS[row.kind],
        value=row.value,
        normalized=row.normalized,
    )


def _to_provider_mapping(row: models.ProviderPlayerMappingRow) -> ProviderIdentityMapping:
    return ProviderIdentityMapping(
        id=ProviderMappingId(row.id),
        player_id=PlayerId(row.player_id),
        provider_key=row.provider_key,
        external_id=row.external_id,
        verified=row.verified,
        verified_by=row.verified_by,
    )


def _to_membership(row: models.PlayerMembershipRow) -> PlayerMembership:
    return PlayerMembership(
        id=MembershipId(row.id),
        player_id=PlayerId(row.player_id),
        club_id=ClubId(row.club_id),
        start=row.start_date.date(),
        end=row.end_date.date() if row.end_date else None,
        kind=_MEMBERSHIP_KINDS[row.kind],
    )


def _to_field_confidence(row: models.PlayerFieldConfidenceRow) -> FieldConfidence:
    return FieldConfidence(
        id=FieldConfidenceId(row.id),
        player_id=PlayerId(row.player_id),
        field_name=row.field_name,
        confidence=row.confidence,
        note=row.note,
    )


def _to_identity_resolution(row: models.IdentityResolutionRow) -> IdentityResolution:
    return IdentityResolution(
        id=IdentityResolutionId(row.id),
        primary_player_id=PlayerId(row.primary_player_id),
        secondary_player_id=PlayerId(row.secondary_player_id),
        decision=ResolutionDecision(row.decision),
        score=row.score,
        method=row.method,
        actor=row.actor,
        note=row.note,
    )
