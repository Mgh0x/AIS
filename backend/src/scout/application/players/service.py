"""Player identity service (FAZ 018).

Single entry point for identity management: attach aliases, provider bridges,
club memberships and per-field confidence values; scan the corpus for duplicate
candidate pairs using blocking+Fellegi-Sunter weighted scoring; and record
resolution decisions (merge/reject) with audit trail.
"""

from __future__ import annotations

from scout.application.ports import (
    IdentityProfile,
    IdentityRepository,
    PlayerRepository,
)
from scout.domain.players.entities import (
    AliasKind,
    DuplicateBucket,
    DuplicateCandidate,
    FieldConfidence,
    IdentityResolution,
    MembershipKind,
    PlayerAlias,
    PlayerMembership,
    ProviderIdentityMapping,
    ResolutionDecision,
)
from scout.domain.players.identity import blocked_pairs, normalize_name, score_pair
from scout.shared import (
    AliasId,
    ClubId,
    FieldConfidenceId,
    IdentityResolutionId,
    MembershipId,
    PlayerId,
    ProviderMappingId,
)


class IdentityConflictError(ValueError):
    """A provider bridge is already attached to a different player."""

    def __init__(self, provider_key: str, external_id: str, existing: PlayerId) -> None:
        self.provider_key = provider_key
        self.external_id = external_id
        self.existing = existing
        super().__init__(
            f"provider bridge {provider_key}:{external_id} already attached to {existing}"
        )


class MergeRequiresReviewError(ValueError):
    """Auto-merge refused; the pair sits in the REVIEW bucket."""


class PlayerIdentityService:
    def __init__(self, repo: IdentityRepository, players: PlayerRepository) -> None:
        self._repo = repo
        self._players = players

    # --------------------------------------------------------- identity reads

    async def get_identity(self, player_id: PlayerId) -> IdentityProfile:
        player = await self._players.get(player_id)
        if player is None:
            raise LookupError(f"player {player_id} not found")
        aliases = await self._repo.list_aliases(player_id)
        mappings = await self._repo.list_provider_mappings(player_id)
        memberships = await self._repo.list_memberships(player_id)
        confidences = await self._repo.list_field_confidences(player_id)
        return IdentityProfile(
            player_id=player_id,
            aliases=aliases,
            provider_mappings=mappings,
            memberships=memberships,
            field_confidences=confidences,
        )

    # ---------------------------------------------------------- attach helpers

    async def attach_alias(self, player_id: PlayerId, kind: AliasKind, value: str) -> PlayerAlias:
        alias = PlayerAlias(
            id=AliasId(),
            player_id=player_id,
            kind=kind,
            value=value,
            normalized=normalize_name(value),
        )
        await self._repo.add_alias(alias)
        return alias

    async def attach_provider_mapping(
        self,
        player_id: PlayerId,
        provider_key: str,
        external_id: str,
        verified: bool = False,
        verified_by: str | None = None,
    ) -> ProviderIdentityMapping:
        conflict = await self._repo.find_conflicting_provider(provider_key, external_id)
        if conflict is not None and conflict != player_id:
            raise IdentityConflictError(provider_key, external_id, conflict)
        mapping = ProviderIdentityMapping(
            id=ProviderMappingId(),
            player_id=player_id,
            provider_key=provider_key,
            external_id=external_id,
            verified=verified,
            verified_by=verified_by,
        )
        await self._repo.add_provider_mapping(mapping)
        return mapping

    async def attach_membership(
        self,
        player_id: PlayerId,
        club_id: ClubId,
        start: str,
        end: str | None = None,
        kind: MembershipKind = MembershipKind.CONTRACT,
    ) -> PlayerMembership:
        from datetime import date

        start_date = date.fromisoformat(start)
        end_date = date.fromisoformat(end) if end else None
        m = PlayerMembership(
            id=MembershipId(),
            player_id=player_id,
            club_id=club_id,
            start=start_date,
            end=end_date,
            kind=kind,
        )
        await self._repo.add_membership(m)
        return m

    async def set_field_confidence(
        self, player_id: PlayerId, field_name: str, confidence: float, note: str | None = None
    ) -> FieldConfidence:
        record = FieldConfidence(
            id=FieldConfidenceId(),
            player_id=player_id,
            field_name=field_name,
            confidence=confidence,
            note=note,
        )
        await self._repo.set_field_confidence(record)
        return record

    # --------------------------------------------------------- duplicate scan

    async def scan_duplicates(self, *, limit_players: int = 5000) -> list[DuplicateCandidate]:
        page = await self._players.list(q=None, limit=limit_players, offset=0)
        if page.total > limit_players:
            raise ValueError(f"player count {page.total} exceeds scan limit {limit_players}")

        # Load memberships and provider maps once (candidate volume is bounded).
        all_memberships = await self._repo.list_all_memberships()
        all_providers = await self._repo.list_all_provider_mappings()

        # Index memberships + providers by player_id value for O(1) lookups.
        mems: dict[str, list[PlayerMembership]] = {}
        provs: dict[str, set[tuple[str, str]]] = {}
        for m in all_memberships:
            mems.setdefault(str(m.player_id.value), []).append(m)
        for p in all_providers:
            provs.setdefault(str(p.player_id.value), set()).add((p.provider_key, p.external_id))

        candidates: list[DuplicateCandidate] = []
        players_tuple = [(p.id, p.full_name) for p in page.items]
        # page.items already carries every field score_pair needs (birth_date,
        # nationality) — an index built once here replaces two DB round-trips
        # per candidate pair with an in-memory lookup (was O(pairs) queries).
        players_by_id = {str(p.id.value): p for p in page.items}

        for id_a, id_b, _name_a, _name_b in blocked_pairs(players_tuple):
            pk_a, pk_b = str(id_a.value), str(id_b.value)
            shared = bool(provs.get(pk_a, set()) & provs.get(pk_b, set()))
            pa = players_by_id.get(pk_a)
            pb = players_by_id.get(pk_b)
            if pa is None or pb is None:
                continue
            candidate = score_pair(
                primary_player_id=id_a,
                secondary_player_id=id_b,
                name_a=pa.full_name,
                name_b=pb.full_name,
                birth_a=pa.birth_date,
                birth_b=pb.birth_date,
                nationality_a=pa.nationality,
                nationality_b=pb.nationality,
                memberships_a=mems.get(pk_a, []),
                memberships_b=mems.get(pk_b, []),
                shared_provider_bridge=shared,
            )
            if candidate.bucket != DuplicateBucket.NON_MATCH:
                candidates.append(candidate)

        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates

    # ------------------------------------------------------- resolution action

    async def resolve(
        self,
        primary: PlayerId,
        secondary: PlayerId,
        decision: ResolutionDecision,
        actor: str,
        note: str | None = None,
    ) -> dict[str, object]:
        # Build a candidate to verify the score and guard.
        pa = await self._players.get(primary)
        pb = await self._players.get(secondary)
        if pa is None or pb is None:
            raise LookupError("primary or secondary player not found")

        all_mems = await self._repo.list_all_memberships()
        all_provs = await self._repo.list_all_provider_mappings()
        mems: dict[str, list[PlayerMembership]] = {}
        provs: dict[str, set[tuple[str, str]]] = {}
        for m in all_mems:
            mems.setdefault(str(m.player_id.value), []).append(m)
        for p in all_provs:
            provs.setdefault(str(p.player_id.value), set()).add((p.provider_key, p.external_id))
        shared = bool(provs.get(str(primary.value), set()) & provs.get(str(secondary.value), set()))

        candidate = score_pair(
            primary_player_id=primary,
            secondary_player_id=secondary,
            name_a=pa.full_name,
            name_b=pb.full_name,
            birth_a=pa.birth_date,
            birth_b=pb.birth_date,
            nationality_a=pa.nationality,
            nationality_b=pb.nationality,
            memberships_a=mems.get(str(primary.value), []),
            memberships_b=mems.get(str(secondary.value), []),
            shared_provider_bridge=shared,
        )

        method = "auto" if candidate.bucket == DuplicateBucket.MATCH else "manual"
        # Guard: refuse auto-merge on REVIEW-bucket candidates.
        if decision == ResolutionDecision.MERGED:
            if method == "auto" and candidate.bucket != DuplicateBucket.MATCH:
                raise MergeRequiresReviewError(
                    f"auto-merge refused: pair bucket={candidate.bucket.value}"
                )
            if method == "manual" and candidate.bucket == DuplicateBucket.NON_MATCH:
                raise MergeRequiresReviewError("merge refused: pair is below review threshold")
            await self._repo.repoint_children(secondary, primary)
            await self._repo.set_duplicate_of(secondary, primary)
        elif decision == ResolutionDecision.REJECTED:
            # No mutation; record the decision only.
            pass

        resolution = IdentityResolution(
            id=IdentityResolutionId(),
            primary_player_id=primary,
            secondary_player_id=secondary,
            decision=decision,
            score=candidate.score,
            method=method,
            actor=actor,
            note=note,
        )
        await self._repo.record_resolution(resolution)
        return {
            "decision": decision.value,
            "score": candidate.score,
            "method": method,
            "bucket": candidate.bucket.value,
            "description": candidate.describe(),
        }
