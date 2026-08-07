"""Deterministic seed data for local development and integration tests.

Creates: competitions, league strengths, clubs, players, roles, metric
definitions, contextual metrics, an active GLM registry record, and an admin
user. Idempotent per fresh database.

Deliberately tiny (few players) — it exists to exercise the decision
pipeline end-to-end, not to look like real scouting volume.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.common.config import Settings
from scout.domain.metrics.definitions import DEFAULT_METRIC_DEFINITIONS
from scout.domain.metrics.envelope import (
    DataQualityGrade,
    GameState,
)
from scout.features.auth.infrastructure import UserORM, UserRoleORM
from scout.features.auth.password import build_argon2_hasher
from scout.features.tenants.infrastructure import TenantMembershipORM, TenantORM
from scout.infrastructure.db import models
from scout.infrastructure.db.session import SessionFactory

_UUID_NS = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")

# Fixed verification timestamp for the seeded governance ledger. Module-level
# so the licence, provider and dataset steps all stamp the same instant —
# it used to be a local in the middle of one long function, which is exactly
# the kind of hidden cross-section coupling that made the function hard to split.
_SEAL = datetime(2026, 8, 6, tzinfo=UTC)


def _det(seed: str) -> uuid.UUID:
    return uuid.uuid5(_UUID_NS, seed)


PREM = _det("premier-league")
LIGA = _det("la-liga")
BUNDESLIGA = _det("bundesliga")
LIGUE1 = _det("ligue-1")
SERIE_A = _det("serie-a")
UCL = _det("champions-league")
WORLD_CUP = _det("fifa-world-cup")

FIFA = _det("federation:fifa")
UEFA = _det("federation:uefa")
CONMEBOL = _det("federation:conmebol")
CONCACAF = _det("federation:concacaf")
CAF = _det("federation:caf")
AFC = _det("federation:afc")
OFC = _det("federation:ofc")

ENGLAND = _det("country:england")
SPAIN = _det("country:spain")
GERMANY = _det("country:germany")
FRANCE = _det("country:france")
ITALY = _det("country:italy")
PORTUGAL = _det("country:portugal")
USA = _det("country:usa")
BRAZIL = _det("country:brazil")

VENUE_WEMBLEY = _det("venue:wembley")
VENUE_ALLIANZ = _det("venue:allianz-arena")

CLUB_ACADEMY = _det("club:academy-wanderers")

PLAYER_A = _det("player:alex-moreira")
PLAYER_B = _det("player:bruno-cedric")
PLAYER_C = _det("player:carlos-vicente")

ROLE_WINGER = _det("role:rw-4231")
TENANT_DEFAULT = "00000000-0000-4000-8000-000000000001"

SEASON = 2025
SEASON_WC = 2026

_METRIC_PLAN = {
    "expected_threat_p90": {
        PLAYER_A: 1.35,
        PLAYER_B: 0.35,
        PLAYER_C: 0.75,
    },
    "progressive_carries_p90": {
        PLAYER_A: 4.4,
        PLAYER_B: 0.9,
        PLAYER_C: 2.3,
    },
    "final_third_entries_p90": {
        PLAYER_A: 7.2,
        PLAYER_B: 2.2,
        PLAYER_C: 4.8,
    },
    "high_intensity_sprints_p90": {
        PLAYER_A: 32.0,
        PLAYER_B: 15.0,
        PLAYER_C: 24.0,
    },
    "pressing_intensity": {
        PLAYER_A: 0.28,
        PLAYER_B: 0.10,
        PLAYER_C: 0.19,
    },
}

_OPPONENT_INDEX = 0.72
_LEAGUE_INDEX = 0.85


def _license(
    code: str,
    name: str,
    family: str,
    *,
    url: str,
    attribution_required: bool | None,
    commercial_allowed: bool | None,
    redistribution_allowed: bool | None,
    share_alike: bool | None,
    ai_training_allowed: bool | None,
    conformant: bool,
    notes: str,
) -> models.LicenseRow:
    """Build a licensing-ledger row (FAZ 019) from the declared obligations."""
    return models.LicenseRow(
        id=_det(f"license:{code}"),
        code=code,
        name=name,
        family=family,
        attribution_required=attribution_required,
        commercial_allowed=commercial_allowed,
        redistribution_allowed=redistribution_allowed,
        share_alike=share_alike,
        ai_training_allowed=ai_training_allowed,
        open_definition_conformant=conformant,
        url=url,
        notes=notes,
        source="seed",
        version="1",
    )


async def _seed_reference(session: AsyncSession) -> None:
    """FAZ 017 reference universe: federations, countries, venues, positions.

    Deterministic and idempotent per fresh database; real provider IDs
    (StatsBomb open-data competitions.json) are recorded in provider_ids so
    later ingestion phases (FAZ 021+) can map without inventing data.
    """
    # --- federations (FIFA statutes hierarchy, R2026-015) ---
    session.add_all(
        [
            models.FederationRow(
                id=FIFA, code="FIFA", name="FIFA", kind="world", source="seed", version="1"
            ),
            models.FederationRow(
                id=UEFA,
                code="UEFA",
                name="UEFA",
                kind="confederation",
                parent_id=FIFA,
                source="seed",
                version="1",
            ),
            models.FederationRow(
                id=CONMEBOL,
                code="CONMEBOL",
                name="CONMEBOL",
                kind="confederation",
                parent_id=FIFA,
                source="seed",
                version="1",
            ),
            models.FederationRow(
                id=CONCACAF,
                code="CONCACAF",
                name="CONCACAF",
                kind="confederation",
                parent_id=FIFA,
                source="seed",
                version="1",
            ),
            models.FederationRow(
                id=CAF,
                code="CAF",
                name="CAF",
                kind="confederation",
                parent_id=FIFA,
                source="seed",
                version="1",
            ),
            models.FederationRow(
                id=AFC,
                code="AFC",
                name="AFC",
                kind="confederation",
                parent_id=FIFA,
                source="seed",
                version="1",
            ),
            models.FederationRow(
                id=OFC,
                code="OFC",
                name="OFC",
                kind="confederation",
                parent_id=FIFA,
                source="seed",
                version="1",
            ),
        ]
    )
    await session.flush()
    # --- countries (ISO 3166-1 alpha-3) ---
    session.add_all(
        [
            models.CountryRow(
                id=ENGLAND,
                code="ENG",
                name="England",
                federation_id=UEFA,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=SPAIN,
                code="ESP",
                name="Spain",
                federation_id=UEFA,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=GERMANY,
                code="GER",
                name="Germany",
                federation_id=UEFA,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=FRANCE,
                code="FRA",
                name="France",
                federation_id=UEFA,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=ITALY,
                code="ITA",
                name="Italy",
                federation_id=UEFA,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=PORTUGAL,
                code="POR",
                name="Portugal",
                federation_id=UEFA,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=USA,
                code="USA",
                name="United States",
                federation_id=CONCACAF,
                source="seed",
                version="1",
            ),
            models.CountryRow(
                id=BRAZIL,
                code="BRA",
                name="Brazil",
                federation_id=CONMEBOL,
                source="seed",
                version="1",
            ),
        ]
    )
    await session.flush()
    # --- venues ---
    session.add_all(
        [
            models.VenueRow(
                id=VENUE_WEMBLEY,
                name="Wembley Stadium",
                city="London",
                country_id=ENGLAND,
                capacity=90000,
                is_neutral=True,
                source="seed",
                version="1",
            ),
            models.VenueRow(
                id=VENUE_ALLIANZ,
                name="Allianz Arena",
                city="Munich",
                country_id=GERMANY,
                capacity=75000,
                is_neutral=False,
                source="seed",
                version="1",
            ),
        ]
    )
    # --- positions (canonical on-pitch taxonomy, StatsBomb-aligned) ---
    positions: list[tuple[str, str, str, str, str | None]] = [
        # code, name, line, side, description
        ("GK", "Goalkeeper", "goalkeeper", "center", None),
        ("RB", "Right Back", "defender", "right", None),
        ("RCB", "Right Center Back", "defender", "right", None),
        ("CB", "Center Back", "defender", "center", None),
        ("LCB", "Left Center Back", "defender", "left", None),
        ("LB", "Left Back", "defender", "left", None),
        ("RWB", "Right Wing Back", "defender", "right", None),
        ("LWB", "Left Wing Back", "defender", "left", None),
        ("RDM", "Right Defensive Midfielder", "midfielder", "right", None),
        ("CDM", "Center Defensive Midfielder", "midfielder", "center", None),
        ("LDM", "Left Defensive Midfielder", "midfielder", "left", None),
        ("RM", "Right Midfielder", "midfielder", "right", None),
        ("RCM", "Right Center Midfielder", "midfielder", "right", None),
        ("CM", "Center Midfielder", "midfielder", "center", None),
        ("LCM", "Left Center Midfielder", "midfielder", "left", None),
        ("LM", "Left Midfielder", "midfielder", "left", None),
        ("RW", "Right Winger", "forward", "right", None),
        ("RAM", "Right Attacking Midfielder", "forward", "right", None),
        ("CAM", "Center Attacking Midfielder", "forward", "center", None),
        ("LAM", "Left Attacking Midfielder", "forward", "left", None),
        ("LW", "Left Winger", "forward", "left", None),
        ("RS", "Right Striker", "forward", "right", None),
        ("ST", "Striker", "forward", "center", None),
        ("LS", "Left Striker", "forward", "left", None),
        ("CF", "Center Forward", "forward", "center", None),
    ]
    session.add_all(
        [
            models.PositionRow(
                id=_det(f"position:{code}"),
                code=code,
                name=name,
                line=line,
                side=side,
                description=description,
                source="seed",
                version="1",
            )
            for code, name, line, side, description in positions
        ]
    )
    await session.flush()


async def _seed_tenant(session: AsyncSession) -> None:
    """The default tenant. Everything tenant-scoped below depends on this row."""
    session.add(
        TenantORM(
            id=TENANT_DEFAULT,
            slug="scout-default",
            name="SCOUT Development",
            status="active",
        )
    )
    await session.flush()


async def _seed_competitions(session: AsyncSession) -> None:
    """Competitions. Depends on federations from `_seed_reference`."""
    # --- competitions ---
    session.add_all(
        [
            models.CompetitionRow(
                id=PREM,
                name="Premier League",
                country="England",
                tier=1,
                domain="club",
                federation_id=UEFA,
                gender="male",
                source="seed",
                version="1",
            ),
            models.CompetitionRow(
                id=LIGA,
                name="La Liga",
                country="Spain",
                tier=1,
                domain="club",
                federation_id=UEFA,
                gender="male",
                source="seed",
                version="1",
            ),
            models.CompetitionRow(
                id=BUNDESLIGA,
                name="1. Bundesliga",
                country="Germany",
                tier=1,
                domain="club",
                federation_id=UEFA,
                gender="male",
                source="seed",
                version="1",
            ),
            models.CompetitionRow(
                id=LIGUE1,
                name="Ligue 1",
                country="France",
                tier=1,
                domain="club",
                federation_id=UEFA,
                gender="male",
                source="seed",
                version="1",
            ),
            models.CompetitionRow(
                id=SERIE_A,
                name="Serie A",
                country="Italy",
                tier=1,
                domain="club",
                federation_id=UEFA,
                gender="male",
                source="seed",
                version="1",
            ),
            models.CompetitionRow(
                id=UCL,
                name="Champions League",
                country="Europe",
                tier=0,
                domain="club",
                federation_id=UEFA,
                gender="male",
                source="seed",
                version="1",
            ),
            models.CompetitionRow(
                id=WORLD_CUP,
                name="FIFA World Cup",
                country="International",
                tier=1,
                domain="international",
                federation_id=FIFA,
                gender="male",
                source="seed",
                version="1",
            ),
        ]
    )
    await session.flush()


async def _seed_competition_provider_ids(session: AsyncSession) -> None:
    """Provider ids for competitions.

    Must run AFTER the competitions exist: migration 0012 validates
    `entity_id` against the real table for its `entity_type` (RISK-025).
    """
    # --- provider ids for competitions (verified from StatsBomb open-data
    # competitions.json) — must come after competitions are flushed above:
    # provider_ids.entity_id is now referentially validated (migration 0012,
    # RISK-025) against the real competitions table, and this previously ran
    # inside `_seed_reference()` before any CompetitionRow existed. It only
    # ever "worked" because nothing checked it until now.
    session.add_all(
        [
            models.ProviderIdRow(
                id=_det(f"sb-comp:{cid}"),
                entity_type="competition",
                entity_id=cid,
                provider="statsbomb",
                provider_key=str(key),
                source="seed",
                version="1",
            )
            for cid, key in [
                (PREM, 2),
                (LIGA, 11),
                (BUNDESLIGA, 9),
                (LIGUE1, 7),
                (SERIE_A, 12),
                (UCL, 16),
                (WORLD_CUP, 43),
            ]
        ]
    )
    await session.flush()


async def _seed_seasons(session: AsyncSession) -> None:
    """Seasons. Depends on competitions."""
    # --- seasons (competition structure) ---
    season_rows = [
        models.SeasonRow(
            id=_det(f"season:{comp}:{year}"),
            competition_id=comp,
            season_year=year,
            name=name,
            source="seed",
            version="1",
        )
        for comp, year, name in [
            (PREM, SEASON, "Premier League 2025/26"),
            (LIGA, SEASON, "La Liga 2025/26"),
            (BUNDESLIGA, SEASON, "1. Bundesliga 2025/26"),
            (LIGUE1, SEASON, "Ligue 1 2025/26"),
            (SERIE_A, SEASON, "Serie A 2025/26"),
            (UCL, SEASON, "Champions League 2025/26"),
            (WORLD_CUP, SEASON_WC, "FIFA World Cup 2026"),
        ]
    ]
    session.add_all(season_rows)
    await session.flush()


async def _seed_stages(session: AsyncSession) -> None:
    """Stages. Depends on seasons."""
    # --- stages ---
    session.add_all(
        [
            models.StageRow(
                id=_det(f"stage:{comp}:{year}:league"),
                season_id=_det(f"season:{comp}:{year}"),
                name="League phase",
                kind="league",
                stage_order=0,
                source="seed",
                version="1",
            )
            for comp, year in [
                (PREM, SEASON),
                (LIGA, SEASON),
                (BUNDESLIGA, SEASON),
                (LIGUE1, SEASON),
                (SERIE_A, SEASON),
            ]
        ]
    )
    session.add_all(
        [
            models.StageRow(
                id=_det(f"stage:{UCL}:{SEASON}:league"),
                season_id=_det(f"season:{UCL}:{SEASON}"),
                name="League phase",
                kind="league",
                stage_order=0,
                source="seed",
                version="1",
            ),
            models.StageRow(
                id=_det(f"stage:{UCL}:{SEASON}:knockout"),
                season_id=_det(f"season:{UCL}:{SEASON}"),
                name="Knockout rounds",
                kind="knockout",
                stage_order=1,
                source="seed",
                version="1",
            ),
        ]
    )
    session.add_all(
        [
            models.StageRow(
                id=_det(f"stage:{WORLD_CUP}:{SEASON_WC}:group"),
                season_id=_det(f"season:{WORLD_CUP}:{SEASON_WC}"),
                name="Group stage",
                kind="group",
                stage_order=0,
                source="seed",
                version="1",
            ),
            models.StageRow(
                id=_det(f"stage:{WORLD_CUP}:{SEASON_WC}:knockout"),
                season_id=_det(f"season:{WORLD_CUP}:{SEASON_WC}"),
                name="Knockout rounds",
                kind="knockout",
                stage_order=1,
                source="seed",
                version="1",
            ),
        ]
    )
    await session.flush()


async def _seed_league_strengths(session: AsyncSession) -> None:
    """League strength indices. Depends on competitions."""
    session.add_all(
        [
            models.LeagueStrengthRow(
                id=_det("ls:prem:2025"),
                competition_id=PREM,
                season=SEASON,
                index=_LEAGUE_INDEX,
                methodology="seed-elo",
                source="seed",
                version="1",
            ),
            models.LeagueStrengthRow(
                id=_det("ls:liga:2025"),
                competition_id=LIGA,
                season=SEASON,
                index=0.80,
                methodology="seed-elo",
                source="seed",
                version="1",
            ),
        ]
    )
    await session.flush()


async def _seed_clubs(session: AsyncSession) -> None:
    """Clubs.

    Depends on competitions, venues and countries. Migration 0014 requires
    `country` to match `country_id`'s `countries.name` (RISK-032).
    """
    session.add(
        models.ClubRow(
            id=CLUB_ACADEMY,
            name="Academy Wanderers",
            short_code="ACW",
            country="England",
            competition_id=PREM,
            tactical_system="4-2-3-1",
            budget_minor=500_000_000,
            venue_id=VENUE_WEMBLEY,
            country_id=ENGLAND,
            founded_year=1901,
            source="seed",
            version="1",
        )
    )
    await session.flush()


async def _seed_players(session: AsyncSession) -> None:
    """Players. Depends on clubs."""

    def _player(pid: uuid.UUID, name: str, position: str, value: int) -> models.PlayerRow:
        return models.PlayerRow(
            id=pid,
            full_name=name,
            birth_date=datetime(2001, 6, 1, tzinfo=UTC),
            nationality="Portugal",
            preferred_foot="right",
            position=position,
            market_value_minor=value,
            status="active",
            source="seed",
            version="1",
        )

    session.add_all(
        [
            _player(PLAYER_A, "Alex Moreira", "RW", 42_000_000),
            _player(PLAYER_B, "Bruno Cedric", "RW", 3_000_000),
            _player(PLAYER_C, "Carlos Vicente", "RW", 12_000_000),
        ]
    )
    await session.flush()


async def _seed_roles(session: AsyncSession) -> None:
    """Role definitions."""
    # --- role ---
    session.add(
        models.RoleRow(
            id=ROLE_WINGER,
            name="Right Winger — 4-2-3-1 (high press)",
            category="forward",
            formation_context="4-2-3-1",
            description="Wide attacker in a possession-press system; carries, "
            "creates via final-third threat, presses from the front.",
            source="seed",
            version="1",
        )
    )
    await session.flush()


async def _seed_role_requirements(session: AsyncSession) -> None:
    """Role requirements. Depends on roles and on registered metric keys."""
    reqs = [
        (
            "expected_threat_p90",
            0.30,
            "higher_is_better",
            1.0,
            "Creates danger in the final third via expected threat.",
        ),
        (
            "progressive_carries_p90",
            0.25,
            "higher_is_better",
            3.0,
            "Progresses the ball upfield under pressure.",
        ),
        (
            "final_third_entries_p90",
            0.20,
            "higher_is_better",
            5.0,
            "Reaches the final third and receives between the lines.",
        ),
        (
            "high_intensity_sprints_p90",
            0.15,
            "higher_is_better",
            25.0,
            "Off-ball sprints supporting transitions and crosses.",
        ),
        (
            "pressing_intensity",
            0.10,
            "higher_is_better",
            0.15,
            "Pressing volume that suits the high-press system.",
        ),
    ]
    for _, (metric, w, direction, target, semantics) in enumerate(reqs):
        session.add(
            models.RoleRequirementRow(
                id=_det(f"req:{ROLE_WINGER}:{metric}"),
                role_id=ROLE_WINGER,
                metric_key=metric,
                weight=w,
                direction=direction,
                target=target,
                semantics=semantics,
                source="seed",
                version="1",
            )
        )
    await session.flush()


async def _seed_metrics(session: AsyncSession) -> None:
    """Metric definitions, percentile anchors and contextual metrics.

    Depends on players, competitions and seasons.
    """
    # --- metric definitions + anchors ---
    for defn in DEFAULT_METRIC_DEFINITIONS.values():
        session.add(
            models.MetricDefinitionRow(
                id=_det(f"mdef:{defn.metric_key}"),
                metric_key=defn.metric_key,
                family=defn.family,
                units=defn.units,
                aggregation=defn.aggregation,
                description=defn.description,
                higher_is_better=defn.higher_is_better,
                anchors={
                    "points": [[q, v] for q, v in (defn.anchors.points if defn.anchors else ())]
                },
                source="seed",
                version=defn.version,
            )
        )

    # --- contextual metrics per player ---
    minutes = 1620  # 18 games ≈ above MGU of 10
    samples = 810
    for metric, plan in _METRIC_PLAN.items():
        for player_id, per90 in plan.items():
            for state in GameState:
                state_factor = 1.0
                if state == GameState.SET_PIECE:
                    state_factor = 0.3
                elif state == GameState.OPEN_LEAD:
                    state_factor = 0.9
                elif state == GameState.OPEN_TRAIL:
                    state_factor = 1.15
                state_per90 = per90 * state_factor
                session.add(
                    models.PlayerSeasonMetricRow(
                        id=_det(f"psm:{player_id}:{metric}:{state.value}"),
                        player_id=player_id,
                        metric_key=metric,
                        competition_id=PREM,
                        season=SEASON,
                        role_id=None,
                        game_state=state.value,
                        opponent_quality_index=_OPPONENT_INDEX,
                        league_strength_index=_LEAGUE_INDEX,
                        value=state_per90 * 18,
                        per90=state_per90,
                        deviation=state_per90 * 0.20,
                        minutes=minutes,
                        samples=samples,
                        reliability=min(1.0, minutes / (10 * 90)),
                        confidence=0.9,
                        data_quality=DataQualityGrade.A.value,
                        source="seed",
                        version="1",
                    )
                )
    await session.flush()


async def _seed_model_registry(session: AsyncSession) -> None:
    """The active calibrated-GLM registry record.

    `PipelineRoot.service()` fails closed without it (RISK-021).
    """
    # --- model registry (active GLM) ---
    session.add(
        models.ModelRegistryRow(
            id=_det("model:glm:v1"),
            model_name="calibrated-glm",
            model_version="calibrated-glm-v1",
            training_version="features-2026-01",
            status="active",
            params={
                "intercept": -0.9,
                "coefficients": {
                    "expected_threat_p90": 1.6,
                    "progressive_carries_p90": 1.1,
                    "final_third_entries_p90": 0.9,
                    "high_intensity_sprints_p90": 0.6,
                    "pressing_intensity": 0.8,
                },
                "ci_half_width": 0.15,
            },
            metrics_snapshot={"log_loss": 0.55, "coverage": 0.9},
            artifact_uri="registry://calibrated-glm/calibrated-glm-v1",
            source="seed",
            version="1",
        )
    )


async def _seed_licenses(session: AsyncSession) -> None:
    """Licence ledger (FAZ 019)."""
    # --- FAZ 019 licensing ledger: licenses, providers, datasets ---
    _license_rows = [
        _license(
            "cc0-1.0",
            "CC0 1.0 Universal (Public Domain Dedication)",
            "public-domain",
            url="https://creativecommons.org/publicdomain/zero/1.0/",
            attribution_required=False,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            conformant=True,
            notes="Public domain dedication — no conditions (R2026-015).",
        ),
        _license(
            "cc-by-4.0",
            "Creative Commons Attribution 4.0",
            "creative-commons",
            url="https://creativecommons.org/licenses/by/4.0/",
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            conformant=True,
            notes="Attribution required; commercial reuse permitted (R2026-015).",
        ),
        _license(
            "cc-by-sa-4.0",
            "Creative Commons Attribution-ShareAlike 4.0",
            "creative-commons",
            url="https://creativecommons.org/licenses/by-sa/4.0/",
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=True,
            ai_training_allowed=True,
            conformant=True,
            notes="Attribution + share-alike on adaptations (R2026-015).",
        ),
        _license(
            "cc-by-nc-sa-4.0",
            "Creative Commons Attribution-NonCommercial-ShareAlike 4.0",
            "creative-commons",
            url="https://creativecommons.org/licenses/by-nc-sa/4.0/",
            attribution_required=True,
            commercial_allowed=False,
            redistribution_allowed=True,
            share_alike=True,
            ai_training_allowed=False,
            conformant=False,
            notes="NC terms restrict commercial exploitation — recorded conservatively: model "
            "training for the commercial platform treated as non-permitted; NOT Open-Definition "
            "conformant (R2026-015).",
        ),
        _license(
            "odc-pddl-1.0",
            "Open Data Commons Public Domain Dedication and License 1.0",
            "open-data-commons",
            url="https://opendatacommons.org/licenses/pddl/1-0/",
            attribution_required=False,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            conformant=True,
            notes="Public domain for databases (R2026-015).",
        ),
        _license(
            "odc-by-1.0",
            "Open Data Commons Attribution License 1.0",
            "open-data-commons",
            url="https://opendatacommons.org/licenses/by/1-0/",
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=False,
            ai_training_allowed=True,
            conformant=True,
            notes="Attribution-only; drafted around database rights (R2026-015).",
        ),
        _license(
            "odbl-1.0",
            "Open Database License 1.0",
            "open-data-commons",
            url="https://opendatacommons.org/licenses/odbl/1-0/",
            attribution_required=True,
            commercial_allowed=True,
            redistribution_allowed=True,
            share_alike=True,
            ai_training_allowed=True,
            conformant=True,
            notes="Attribution + share-alike binding *adapted databases made public*, not works "
            "produced from them (R2026-015).",
        ),
        _license(
            "commercial-proprietary",
            "Commercial Proprietary Agreement",
            "commercial",
            url="",
            attribution_required=None,
            commercial_allowed=None,
            redistribution_allowed=None,
            share_alike=None,
            ai_training_allowed=None,
            conformant=False,
            notes="Bespoke commercial contract — obligations are recorded per contract at "
            "verification time; unverified flags block ingest (RISK-008).",
        ),
        _license(
            "statsbomb-open-data-agreement",
            "StatsBomb Open Data User Agreement",
            "custom",
            url="https://github.com/statsbomb/open-data/blob/master/LICENSE.pdf",
            attribution_required=True,
            commercial_allowed=None,
            redistribution_allowed=None,
            share_alike=None,
            ai_training_allowed=None,
            conformant=False,
            notes="Official distribution ships a custom user agreement (LICENSE.pdf); README "
            "requires attribution + logo ('state the data source as StatsBomb and use our "
            "logo'). Community mirrors label the dataset CC BY-SA 4.0. Flags are intentionally "
            "tri-state where the agreement is silent; verify exact commercial/export terms at "
            "FAZ 022 before the adapter ships (R2026-015).",
        ),
    ]
    for row in _license_rows:
        session.add(row)

    await session.flush()


async def _seed_providers(session: AsyncSession) -> None:
    """Data providers. Depends on licences."""
    _providers = [
        (
            "statsbomb",
            "StatsBomb",
            "official",
            "https://github.com/statsbomb/open-data",
            "open@statsbomb.com",
            "verified",
            "Official event + 360 open-data distribution; commercial API (Hudl) is paid-only "
            "(R2026-015).",
        ),
        (
            "skillcorner",
            "SkillCorner",
            "commercial",
            "https://www.skillcorner.com/",
            None,
            "unverified",
            "Tracking data candidate — licensing unverified; no dataset registered so ingest is "
            "blocked (RISK-008 / DATA_SOURCES).",
        ),
        (
            "second-spectrum",
            "Second Spectrum",
            "commercial",
            "https://www.secondspectrum.com/",
            None,
            "unverified",
            "Tracking data candidate; stadium-installed systems — licensing + contract specific; "
            "unverified (DATA_SOURCES).",
        ),
        (
            "stats-perform",
            "Stats Perform (Opta)",
            "commercial",
            "https://www.statsperform.com/",
            None,
            "unverified",
            "Opta event data candidate; licence-bound commercial product — unverified "
            "(DATA_SOURCES).",
        ),
        (
            "transfermarkt",
            "Transfermarkt",
            "market",
            "https://www.transfermarkt.com/",
            None,
            "unverified",
            "Market metadata candidate — ToS/licensing risk; revisit legality before any "
            "scraping (FAZ 073, DATA_SOURCES).",
        ),
    ]
    session.add_all(
        [
            models.ProviderRow(
                id=_det(f"provider:{slug}"),
                name=name,
                kind=kind,
                canonical_url=url,
                verification=verification,
                contact_email=contact,
                verified_at=_SEAL if verification == "verified" else None,
                notes=notes,
                source="seed",
                version="1",
            )
            for slug, name, kind, url, contact, verification, notes in _providers
        ]
    )
    await session.flush()


async def _seed_datasets(session: AsyncSession) -> None:
    """Datasets. Depends on providers and licences."""
    session.add(
        models.DatasetRow(
            id=_det("dataset:statsbomb-open-data"),
            provider_id=_det("provider:statsbomb"),
            license_id=_det("license:statsbomb-open-data-agreement"),
            name="statsbomb-open-data",
            coverage="Selected competitions incl. men's & women's World Cups, women's leagues; "
            "community label CC BY-SA 4.0",
            attribution="Data provided by StatsBomb via StatsBomb Open Data",
            permitted_uses={"research": True, "product_derived_metrics": True},
            export_restrictions={"redistribution": "share_alike_required"},
            status="verified",
            verified_at=_SEAL,
            verification_ref="R2026-015 (2026-08-06): official user agreement LICENSE.pdf; "
            "FAZ 022 adapter gate re-verifies exact commercial/export terms",
            notes="First dataset exercised end-to-end by the open-data adapter (FAZ 022).",
            source="seed",
            version="1",
        )
    )
    await session.flush()


async def _seed_dataset_capabilities(session: AsyncSession) -> None:
    """Data-availability facts for the licence-checked dataset (FAZ 021).

    Demonstrates the zero-vs-unknown model for the first named, license-
    checked open data source (StatsBomb Open Data): capabilities it *is*
    known to provide are ``PROVIDED`` with a NULL count ("known available,
    coverage not yet counted" — never coerced to zero); capabilities it does
    not carry are ``NOT_PROVIDED`` (structurally distinct from zero counts).
    Counts are filled in by later phases (FAZ 022+ adapter) as coverage is
    measured.
    """
    dataset_id = _det("dataset:statsbomb-open-data")
    for capability, status in (
        ("basic_match_data", "provided"),
        ("player_appearances", "provided"),
        ("event_data", "provided"),
        ("shot_data", "provided"),
        ("tracking_data", "not_provided"),
        ("video", "not_provided"),
        ("scout_reports", "not_provided"),
        ("physical_data", "not_provided"),
    ):
        session.add(
            models.DatasetCapabilityRow(
                id=_det(f"capability:statsbomb-open-data:{capability}"),
                dataset_id=dataset_id,
                capability=capability,
                status=status,
                count=None,
                notes="Global dataset-level availability; per-competition coverage "
                "populated by the FAZ 022 adapter as it is measured.",
                source="seed",
                version="1",
            )
        )
    await session.flush()


async def _seed_users(session: AsyncSession) -> None:
    """Dev admin user, its roles and its tenant membership. Depends on the tenant."""
    # --- users (RBAC) ---
    # Real Argon2id hash (FAZ 013) of a DEV-ONLY password. Provisioning of real
    # users/hashes is an ops concern (FAZ 097); this only unblocks dev login.
    admin_hash = build_argon2_hasher().hash("admin-dev-password")
    session.add(
        UserORM(
            id=_det("user:admin"),
            email="admin@scout.local",
            password_hash=admin_hash,
            display_name="Admin",
            active=True,
        )
    )
    await session.flush()
    session.add(
        UserRoleORM(id=_det("userrole:admin"), user_id=_det("user:admin"), role_name="admin")
    )
    session.add(
        UserRoleORM(
            id=_det("userrole:platform-admin"),
            user_id=_det("user:admin"),
            role_name="platform_admin",
        )
    )
    session.add(
        TenantMembershipORM(
            id=_det("membership:admin:scout-default"),
            user_id=_det("user:admin"),
            tenant_id=TENANT_DEFAULT,
            role_name="platform_admin",
            active=True,
            source="seed",
            version="1",
        )
    )


async def seed(session: AsyncSession) -> None:
    """Seed deterministic development data.

    Idempotent: returns immediately if the registry record already exists.

    The call order below is the FK dependency order and is load-bearing —
    each step's docstring states what it depends on. Reordering these calls
    is how RISK-025 happened (provider ids inserted before their
    competitions), so add new steps at the position their dependencies
    allow, not at the end.
    """
    if await session.scalar(select(models.ModelRegistryRow.id).limit(1)) is not None:
        return
    await _seed_tenant(session)
    await _seed_reference(session)
    await _seed_competitions(session)
    await _seed_competition_provider_ids(session)
    await _seed_seasons(session)
    await _seed_stages(session)
    await _seed_league_strengths(session)
    await _seed_clubs(session)
    await _seed_players(session)
    await _seed_roles(session)
    await _seed_role_requirements(session)
    await _seed_metrics(session)
    await _seed_model_registry(session)
    await _seed_licenses(session)
    await _seed_providers(session)
    await _seed_datasets(session)
    await _seed_dataset_capabilities(session)
    await _seed_users(session)


async def main() -> None:
    settings = _load_settings()
    sf = SessionFactory(settings)
    async with sf.session() as session:
        await seed(session)
        await session.commit()
    await sf.dispose()


def _load_settings() -> Settings:
    from scout.common.config import get_settings

    return get_settings()


if __name__ == "__main__":
    asyncio.run(main())
