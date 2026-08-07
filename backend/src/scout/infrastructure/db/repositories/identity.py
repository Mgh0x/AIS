"""Player identity repository (SQLAlchemy)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import IdentityRepository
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
from scout.infrastructure.db import models
from scout.shared import (
    AliasId,
    ClubId,
    FieldConfidenceId,
    IdentityResolutionId,
    MembershipId,
    PlayerId,
    ProviderMappingId,
)

_ALIAS_KINDS = {k.value: k for k in AliasKind}
_MEMBERSHIP_KINDS = {k.value: k for k in MembershipKind}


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
