"""DecisionService integration tests with fakes."""

from __future__ import annotations

from scout.application.decisions.service import DecisionService
from scout.application.ml_ports import (
    FeatureVector,
    ProbabilityModel,
    ProbabilityPrediction,
    RulesCheckResult,
    RulesScorer,
)
from scout.application.ports import (
    ClubRepository,
    DecisionRepository,
    MetricRepository,
    Paged,
    PlayerRepository,
    RoleRepository,
)
from scout.common.ids import new_id
from scout.domain.clubs.entities import Club
from scout.domain.decisions.entities import (
    Decision,
    DecisionOptions,
    Verdict,
)
from scout.domain.metrics.envelope import (
    ContextualMetric,
    DataQualityGrade,
    GameState,
    MetricBundle,
)
from scout.domain.roles.entities import (
    RequirementDirection,
    Role,
    RoleRequirement,
)
from scout.shared import ClubId, DecisionId, PlayerId, RoleId, SourceVersion, TenantId


class FakeClubRepo(ClubRepository):
    def __init__(self, club: Club) -> None:
        self._club = club

    async def get(self, club_id: ClubId) -> Club | None:
        return self._club if club_id == self._club.id else None


class FakePlayerRepo(PlayerRepository):
    def __init__(self) -> None:
        pass

    async def get(self, player_id: PlayerId) -> object | None:
        return object()

    async def list(
        self,
        *,
        q: str | None = None,
        competition_id: object | None = None,
        position: str | None = None,
        status: object | None = None,
        limit: int,
        offset: int,
    ) -> object:
        raise NotImplementedError


class FakeRoleRepo(RoleRepository):
    def __init__(self, role: Role) -> None:
        self._role = role

    async def get(self, role_id: RoleId) -> Role | None:
        return self._role if role_id == self._role.id else None

    async def list(self) -> list[Role]:
        raise NotImplementedError


class FakeMetricRepo(MetricRepository):
    def __init__(self, bundle: MetricBundle) -> None:
        self._bundle = bundle

    async def load_bundle(
        self,
        player_id: PlayerId,
        season: int,
        competition_id: object | None = None,
        metric_version: str = "1",
    ) -> MetricBundle:
        return self._bundle


class FakeScorer(RulesScorer):
    def __init__(self, result: RulesCheckResult) -> None:
        self._result = result

    def score(self, role: Role, bundle: MetricBundle) -> RulesCheckResult:
        return self._result


class FakeModel(ProbabilityModel):
    def __init__(self, probability: float = 0.75) -> None:
        self._probability = probability

    @property
    def model_version(self) -> str:
        return "fake-v1"

    @property
    def training_version(self) -> str:
        return "fake-t1"

    def predict(self, features: FeatureVector) -> ProbabilityPrediction:
        return ProbabilityPrediction(
            probability=self._probability,
            ci_low=0.6,
            ci_high=0.9,
            feature_importance=dict.fromkeys(features.features, 1.0),
            model_version="fake-v1",
            training_version="fake-t1",
        )


class FakeExplainer:
    def enabled(self) -> bool:
        return False

    def explain(self, decision: Decision) -> str | None:
        return None


class FakeDecisionRepo(DecisionRepository):
    def __init__(self) -> None:
        self.saved: list[Decision] = []

    async def save(self, decision: Decision) -> None:
        self.saved.append(decision)

    async def get(self, decision_id: DecisionId, *, tenant_id: TenantId) -> Decision | None:
        raise NotImplementedError

    async def get_by_idempotency_key(self, key: str, *, tenant_id: TenantId) -> Decision | None:
        return next(
            (
                decision
                for decision in self.saved
                if decision.idempotency_key == key and decision.tenant_id == tenant_id
            ),
            None,
        )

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
        raise NotImplementedError


def _role(requirements: list[RoleRequirement]) -> Role:
    return Role(
        id=RoleId(new_id()),
        name="Test Role",
        category="forward",
        formation_context="4-2-3-1",
        description="test",
        requirements=requirements,
    )


def _bundle(metrics: list[ContextualMetric]) -> MetricBundle:
    return MetricBundle(
        player_id=PlayerId(new_id()),
        season=2025,
        metrics=metrics,
        anchors={},
    )


async def test_insufficient_evidence_returns_insufficient_data() -> None:
    role = _role(
        [
            RoleRequirement(
                metric_key="expected_threat_p90",
                weight=0.5,
                direction=RequirementDirection.HIGHER_IS_BETTER,
                target=1.0,
                semantics="creates danger",
            ),
        ],
    )
    metric = ContextualMetric(
        metric_key="expected_threat_p90",
        value=1.0,
        per90=1.0,
        minutes=100,
        samples=10,
        game_state=GameState.OPEN_DRAW,
        opponent_quality_index=0.5,
        league_strength_index=0.5,
        reliability=0.5,
        confidence=0.5,
        ci_low=0.8,
        ci_high=1.2,
        data_quality=DataQualityGrade.B,
        source=SourceVersion(source="seed", version="1"),
    )
    bundle = _bundle([metric])
    rules_result = RulesCheckResult(
        score=0.5,
        per_requirement=(),
        covered_weight=0.4,
        missing_keys=(),
    )
    club_id = ClubId(new_id())
    club = Club(
        id=club_id,
        name="Test Club",
        short_code="TST",
        country="UK",
        competition_id=ClubId(new_id()),
        tactical_system="4-2-3-1",
    )

    service = DecisionService(
        clubs=FakeClubRepo(club),
        players=FakePlayerRepo(),
        roles=FakeRoleRepo(role),
        metrics=FakeMetricRepo(bundle),
        decisions=FakeDecisionRepo(),
        rules=FakeScorer(rules_result),
        model=FakeModel(),
        explainer=FakeExplainer(),
        agreement_weight=0.5,
        data_quality_cap_fallback=0.9,
        recommend_threshold=0.6,
        avoid_threshold=0.4,
        minimum_games=10,
        require_minimum_games=True,
    )

    decision = await service.create(
        club_id=club_id,
        player_id=PlayerId(new_id()),
        role_id=role.id,
        season=2025,
        options=DecisionOptions(),
        tenant_id=TenantId("11111111-1111-1111-1111-111111111111"),
    )
    assert decision.result.verdict is Verdict.INSUFFICIENT_DATA


async def test_decision_save_called_on_success() -> None:
    role = _role(
        [
            RoleRequirement(
                metric_key="expected_threat_p90",
                weight=0.5,
                direction=RequirementDirection.HIGHER_IS_BETTER,
                target=1.0,
                semantics="creates danger",
            ),
        ],
    )
    metric = ContextualMetric(
        metric_key="expected_threat_p90",
        value=1.0,
        per90=1.0,
        minutes=1800,
        samples=100,
        game_state=GameState.OPEN_DRAW,
        opponent_quality_index=0.5,
        league_strength_index=0.5,
        reliability=0.9,
        confidence=0.8,
        ci_low=0.8,
        ci_high=1.2,
        data_quality=DataQualityGrade.A,
        source=SourceVersion(source="seed", version="1"),
    )
    bundle = _bundle([metric])
    rules_result = RulesCheckResult(
        score=0.8,
        per_requirement=(),
        covered_weight=0.5,
        missing_keys=(),
    )
    decision_repo = FakeDecisionRepo()
    club_id = ClubId(new_id())
    club = Club(
        id=club_id,
        name="Test Club",
        short_code="TST",
        country="UK",
        competition_id=ClubId(new_id()),
        tactical_system="4-2-3-1",
    )

    service = DecisionService(
        clubs=FakeClubRepo(club),
        players=FakePlayerRepo(),
        roles=FakeRoleRepo(role),
        metrics=FakeMetricRepo(bundle),
        decisions=decision_repo,
        rules=FakeScorer(rules_result),
        model=FakeModel(probability=0.7),
        explainer=FakeExplainer(),
        agreement_weight=0.5,
        data_quality_cap_fallback=0.9,
        recommend_threshold=0.6,
        avoid_threshold=0.4,
        minimum_games=10,
        require_minimum_games=True,
    )

    decision = await service.create(
        club_id=club_id,
        player_id=PlayerId(new_id()),
        role_id=role.id,
        season=2025,
        options=DecisionOptions(),
        tenant_id=TenantId("11111111-1111-1111-1111-111111111111"),
    )
    assert len(decision_repo.saved) == 1
    assert decision.result.verdict in (
        Verdict.RECOMMENDED,
        Verdict.MONITOR,
        Verdict.AVOID,
    )
