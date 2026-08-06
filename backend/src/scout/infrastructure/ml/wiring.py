"""Composition root: wires the decision pipeline from settings + container.

Keeps plumbing out of domain/application. The model artifact is resolved once
from the registry (falling back to the documented baseline for a fresh DB);
per-request repositories are rebound to the request's session.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.decisions.service import DecisionService
from scout.application.provenance import ProvenanceService
from scout.common.config import Settings
from scout.features.audit.application import AuditService
from scout.features.audit.infrastructure import SQLAlchemyAuditRepository
from scout.infrastructure.db.repositories import (
    SQLClubRepository,
    SQLDecisionRepository,
    SQLMetricRepository,
    SQLModelRegistryRepository,
    SQLPlayerRepository,
    SQLProvenanceRepository,
    SQLRoleRepository,
)
from scout.infrastructure.db.session import SessionFactory
from scout.infrastructure.llm.explainer import GuardedEvidenceExplainer
from scout.infrastructure.ml.calibrated_model import CalibratedLogisticModel
from scout.infrastructure.ml.rules_scorer import RoleRulesScorer

_MODEL_NAME = "calibrated-glm"


class PipelineRoot:
    """Holds immutable pipeline singletons and builds session-bound services."""

    def __init__(self, settings: Settings, session_factory: SessionFactory) -> None:
        self._settings = settings
        self._sf = session_factory
        self._models: dict[str, CalibratedLogisticModel] = {}
        self._scorer = RoleRulesScorer()
        self._explainer = GuardedEvidenceExplainer(enabled=settings.llm_explainer_enabled)

    async def model(self, model_version: str | None = None) -> CalibratedLogisticModel:
        cache_key = model_version or "active"
        cached = self._models.get(cache_key)
        if cached is not None:
            return cached
        async with self._sf.session() as session:
            registry = SQLModelRegistryRepository(session)
            record = await registry.get_active(_MODEL_NAME, model_version)
        if record is None:
            requested = model_version or "active"
            raise RuntimeError(f"no approved model '{_MODEL_NAME}' for version '{requested}'")
        model = CalibratedLogisticModel(record)
        self._models[cache_key] = model
        return model

    def audit(self, session: AsyncSession) -> AuditService:
        return AuditService(SQLAlchemyAuditRepository(session))

    def provenance(self, session: AsyncSession) -> ProvenanceService:
        return ProvenanceService(SQLProvenanceRepository(session))

    async def service(
        self, session: AsyncSession, *, model_version: str | None = None
    ) -> DecisionService:
        settings = self._settings
        model = await self.model(model_version)
        return DecisionService(
            clubs=SQLClubRepository(session),
            players=SQLPlayerRepository(session),
            roles=SQLRoleRepository(session),
            metrics=SQLMetricRepository(session),
            decisions=SQLDecisionRepository(session),
            rules=self._scorer,
            model=model,
            explainer=self._explainer,
            agreement_weight=settings.confidence_agreement_weight,
            data_quality_cap_fallback=settings.confidence_data_quality_cap,
            recommend_threshold=settings.verdict_recommend_threshold,
            avoid_threshold=settings.verdict_avoid_threshold,
            minimum_games=settings.minimum_games_underpinning,
            require_minimum_games=True,
        )


def build_root(settings: Settings, session_factory: SessionFactory) -> PipelineRoot:
    return PipelineRoot(settings, session_factory)
