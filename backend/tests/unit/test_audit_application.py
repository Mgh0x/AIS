"""AuditService use-cases (FAZ 015) — unit, no database.

The service composes the full audit fact (actor/action/target/tenant/change)
and delegates persistence to the repository port; the repository is a fake
that records events in memory, letting the wiring assertions run without a DB.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from scout.features.audit.application import AuditService
from scout.features.audit.domain import (
    AuditEvent,
    AuditPage,
    compute_event_hash,
    verify_chain,
)
from scout.features.audit.ports import AuditRepository
from scout.shared import TenantId

_TENANT = TenantId("11111111-1111-1111-1111-111111111111")
_EPOCH = datetime.min.replace(tzinfo=UTC)


class FakeAuditRepository(AuditRepository):
    """In-memory repo that lays the hash chain down exactly like the SQL one."""

    def __init__(self) -> None:
        self.recorded: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> AuditEvent:
        last_created = self._last_created_at(event.tenant_id)
        if last_created is not None and (
            event.created_at is None or event.created_at <= last_created
        ):
            event.created_at = (last_created + timedelta(microseconds=1)).astimezone(UTC)
        if event.created_at is None:
            event.created_at = datetime.now(UTC)
        prev = self._last_hash(event.tenant_id)
        event.event_hash = compute_event_hash(
            tenant_id=event.tenant_id,
            actor=event.actor,
            action=event.action,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            before=event.before,
            after=event.after,
            created_at=event.created_at,
            prev_hash=prev,
        )
        event.prev_hash = prev
        self.recorded.append(event)
        return event

    def _last_hash(self, tenant_id: TenantId) -> str | None:
        """Mirror of the SQL repo's last-event lookup for the chain head."""
        mine = [e for e in self.recorded if e.tenant_id == tenant_id and e.event_hash is not None]
        if not mine:
            return None
        last = max(mine, key=lambda e: (e.created_at or _EPOCH, e.id.value))
        return last.event_hash

    def _last_created_at(self, tenant_id: TenantId):
        mine = [e.created_at for e in self.recorded if e.tenant_id == tenant_id]
        return max(mine) if mine else None

    async def list(
        self,
        *,
        tenant_id: TenantId,
        action: str | None = None,
        entity_type: str | None = None,
        actor: str | None = None,
        limit: int,
        offset: int,
    ) -> AuditPage:
        items = [
            e
            for e in self.recorded
            if e.tenant_id == tenant_id
            and (action is None or e.action == action)
            and (entity_type is None or e.entity_type == entity_type)
            and (actor is None or e.actor == actor)
        ]
        return AuditPage(
            items=items[offset : offset + limit],
            total=len(items),
            page=offset // limit if limit > 0 else 0,
            page_size=limit,
        )


@pytest.fixture
def service() -> tuple[AuditService, FakeAuditRepository]:
    repo = FakeAuditRepository()
    return AuditService(repo), repo


async def test_record_requires_full_fact(service: tuple[AuditService, FakeAuditRepository]) -> None:
    svc, _repo = service
    with pytest.raises(TypeError):
        await svc.record(tenant_id=_TENANT)  # type: ignore[call-arg]


async def test_record_persists_event(service: tuple[AuditService, FakeAuditRepository]) -> None:
    svc, repo = service
    entity_id = uuid.uuid4()
    event = await svc.record(
        tenant_id=_TENANT,
        actor="analyst-1",
        action="decision.created",
        entity_type="decision",
        entity_id=entity_id,
        after={"verdict": "RECOMMENDED"},
    )
    assert event.id.value is not None
    assert event.created_at is not None
    assert len(repo.recorded) == 1
    assert repo.recorded[0].actor == "analyst-1"
    assert repo.recorded[0].entity_id == entity_id


async def test_list_filters_and_paginates(
    service: tuple[AuditService, FakeAuditRepository],
) -> None:
    svc, _ = service
    for i in range(5):
        await svc.record(
            tenant_id=_TENANT,
            actor=f"actor-{i % 2}",
            action="decision.created",
            entity_type="decision",
            entity_id=uuid.uuid4(),
        )
    page = await svc.list(tenant_id=_TENANT, limit=2, offset=2)
    assert page.total == 5
    assert page.page_size == 2
    assert len(page.items) == 2
    only_actor0 = await svc.list(tenant_id=_TENANT, actor="actor-0", limit=20, offset=0)
    assert only_actor0.total == 3


async def test_other_tenant_is_invisible(service: tuple[AuditService, FakeAuditRepository]) -> None:
    svc, _ = service
    await svc.record(
        tenant_id=_TENANT,
        actor="analyst-1",
        action="decision.created",
        entity_type="decision",
    )
    other = TenantId("22222222-2222-2222-2222-222222222222")
    page = await svc.list(tenant_id=other, limit=20, offset=0)
    assert page.total == 0
    assert page.items == []


async def test_verify_chain_true_for_intact_fakes(
    service: tuple[AuditService, FakeAuditRepository],
) -> None:
    svc, repo = service
    for _ in range(3):
        await svc.record(
            tenant_id=_TENANT,
            actor="analyst-1",
            action="decision.created",
            entity_type="decision",
            entity_id=uuid.uuid4(),
        )
    assert verify_chain(repo.recorded) is True
