"""DecisionService — the single use-case the platform exists for.

Orchestrates: context assembly → rules-check → calibrated model → combine →
optional LLM explanation → persist. Depends only on ports (Protocols) —
fully unit-testable with fakes.
"""

from __future__ import annotations

from dataclasses import replace

from scout.application.decisions.pipeline import combine, strictest_grade
from scout.application.ml_ports import (
    CombineConfig,
    Explainer,
    FeatureVector,
    ProbabilityModel,
    RulesCheckResult,
    RulesScorer,
    build_evidence,
)
from scout.application.ports import (
    ClubRepository,
    DecisionRepository,
    MetricRepository,
    PlayerRepository,
    RoleRepository,
)
from scout.domain.decisions.entities import (
    ComponentResult,
    Decision,
    DecisionContext,
    DecisionOptions,
    DecisionScoreResult,
    Verdict,
)
from scout.domain.metrics.envelope import GameState, MetricBundle
from scout.domain.roles.entities import Role
from scout.shared import ClubId, DecisionId, PlayerId, RoleId, TenantId


class ClubNotFoundError(Exception):
    def __init__(self, club_id: ClubId) -> None:
        self.club_id = club_id
        super().__init__(f"club {club_id} not found")


class PlayerNotFoundError(Exception):
    def __init__(self, player_id: PlayerId) -> None:
        self.player_id = player_id
        super().__init__(f"player {player_id} not found")


class RoleNotFoundError(Exception):
    def __init__(self, role_id: RoleId) -> None:
        self.role_id = role_id
        super().__init__(f"role {role_id} not found")


class DecisionService:
    def __init__(
        self,
        *,
        clubs: ClubRepository,
        players: PlayerRepository,
        roles: RoleRepository,
        metrics: MetricRepository,
        decisions: DecisionRepository,
        rules: RulesScorer,
        model: ProbabilityModel,
        explainer: Explainer,
        agreement_weight: float,
        data_quality_cap_fallback: float,
        recommend_threshold: float,
        avoid_threshold: float,
        minimum_games: int,
        require_minimum_games: bool,
    ) -> None:
        self._clubs = clubs
        self._players = players
        self._roles = roles
        self._metrics = metrics
        self._decisions = decisions
        self._rules = rules
        self._model = model
        self._explainer = explainer
        self._agreement_weight = agreement_weight
        self._data_quality_cap_fallback = data_quality_cap_fallback
        self._recommend_threshold = recommend_threshold
        self._avoid_threshold = avoid_threshold
        self._minimum_games = minimum_games
        self._require_minimum_games = require_minimum_games

    async def create(
        self,
        *,
        club_id: ClubId,
        player_id: PlayerId,
        role_id: RoleId,
        season: int,
        options: DecisionOptions,
        tenant_id: TenantId,
        created_by: str = "system",
        context: DecisionContext | None = None,
        idempotency_key: str | None = None,
    ) -> Decision:
        club = await self._clubs.get(club_id)
        if club is None:
            raise ClubNotFoundError(club_id)
        if await self._players.get(player_id) is None:
            raise PlayerNotFoundError(player_id)
        role = await self._roles.get(role_id)
        if role is None:
            raise RoleNotFoundError(role_id)

        bundle: MetricBundle = await self._metrics.load_bundle(
            player_id,
            season,
            competition_id=club.competition_id,
            metric_version=options.metric_version,
        )
        rules_result: RulesCheckResult = self._rules.score(role, bundle)

        covered = self._covered_weight(role, bundle)
        if covered <= 0.5:
            result = self._insufficient_evidence(rules_result)
        else:
            features, reliabilities = self._feature_vector(role, bundle, options)
            avg_rel = sum(reliabilities) / len(reliabilities) if reliabilities else 0.0
            state_weights = {GameState(k): v for k, v in options.game_state_weights.items()}
            grade = strictest_grade(build_evidence(rules_result, bundle, state_weights))
            vector = FeatureVector(
                features=features,
                avg_reliability=avg_rel,
                data_quality_cap=grade.cap_confidence,
                season=season,
            )
            prediction = self._model.predict(vector)
            components = ComponentResult(
                rules_component=rules_result.score,
                model_component=prediction.probability,
                probability=prediction.probability,
                model_ci=(prediction.ci_low, prediction.ci_high),
                feature_importance=prediction.feature_importance,
                model_version=prediction.model_version,
                training_version=prediction.training_version,
                registry_id=prediction.registry_id,
            )
            evidence = build_evidence(
                rules_result,
                bundle,
                state_weights,
                prediction.feature_importance,
            )
            total_minutes = max((m.minutes for m in bundle.metrics), default=0)
            cfg = CombineConfig(
                agreement_weight=self._agreement_weight,
                data_quality_cap_fallback=self._data_quality_cap_fallback,
                recommend_threshold=self._recommend_threshold,
                avoid_threshold=self._avoid_threshold,
                require_minimum_games=self._require_minimum_games,
            )
            result = combine(
                components,
                evidence,
                cfg,
                total_minutes=total_minutes,
                minimum_games=self._minimum_games,
            )

        decision = Decision(
            id=DecisionId(),
            club_id=club_id,
            player_id=player_id,
            role_id=role_id,
            result=result,
            context=context or DecisionContext(),
            idempotency_key=idempotency_key,
            tenant_id=tenant_id,
            created_by=created_by,
        )
        if options.explain_llm and self._explainer.enabled():
            rationale = self._explainer.explain(decision)
            if rationale:
                decision.result = replace(decision.result, rationale=rationale)
        await self._decisions.save(decision)
        return decision

    async def get(self, decision_id: DecisionId, *, tenant_id: TenantId) -> Decision | None:
        return await self._decisions.get(decision_id, tenant_id=tenant_id)

    async def get_by_idempotency_key(self, key: str, *, tenant_id: TenantId) -> Decision | None:
        return await self._decisions.get_by_idempotency_key(key, tenant_id=tenant_id)

    @staticmethod
    def _covered_weight(role: Role, bundle: MetricBundle) -> float:
        total = sum(r.weight for r in role.requirements)
        if total <= 0.0:
            return 0.0
        covered = sum(r.weight for r in role.requirements if bundle.for_key(r.metric_key))
        return covered / total

    @staticmethod
    def _feature_vector(
        role: Role,
        bundle: MetricBundle,
        options: DecisionOptions,
    ) -> tuple[dict[str, float], list[float]]:
        state_weights = {GameState(k): v for k, v in options.game_state_weights.items()}
        features: dict[str, float] = {}
        reliabilities: list[float] = []
        for req in role.requirements:
            try:
                metric = bundle.coalesced(req.metric_key, state_weights)
            except KeyError:
                continue
            anchors = bundle.anchors.get(req.metric_key)
            percentile = anchors.percentile_of(metric.per90) if anchors else 0.5
            adjusted = percentile if req.direction.value == "higher_is_better" else 1.0 - percentile
            features[req.metric_key] = adjusted
            reliabilities.append(metric.reliability)
        return features, reliabilities

    @staticmethod
    def _insufficient_evidence(rules_result: RulesCheckResult) -> DecisionScoreResult:
        return DecisionScoreResult(
            verdict=Verdict.INSUFFICIENT_DATA,
            score=0.0,
            probability=0.0,
            confidence=0.0,
            ci_low=0.0,
            ci_high=1.0,
            rules_component=rules_result.score,
            model_component=0.0,
            model_version="n/a",
            training_version="n/a",
            data_quality="D",
            rationale="Less than half of the role's requirement weight has reliable data.",
        )
