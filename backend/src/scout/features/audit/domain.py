"""Audit trail domain: event, page, and the tamper-evident hash chain (FAZ 015).

An ``AuditEvent`` is the canonical fact an auditor can query: who (actor), what
(action + target), when (created_at), and the before/after change detail, all
anchored to a tenant. Integrity is proven with a per-tenant SHA-256 chain:
``event_hash`` covers every field of the event plus the previous event's
``event_hash`` (``prev_hash``), so any edit, deletion, or reorder breaks the
chain and ``verify_chain`` detects it (R2026-013).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from scout.shared import AuditEventId, TenantId


@dataclass
class AuditEvent:
    id: AuditEventId
    tenant_id: TenantId
    actor: str
    action: str
    entity_type: str
    entity_id: uuid.UUID | None = None
    before: dict[str, object] | None = None
    after: dict[str, object] | None = None
    prev_hash: str | None = None
    event_hash: str | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class AuditPage:
    items: list[AuditEvent]
    total: int
    page: int
    page_size: int


def _canonical_payload(
    *,
    tenant_id: TenantId,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: object | None,
    before: dict[str, object] | None,
    after: dict[str, object] | None,
    created_at: datetime | None,
    prev_hash: str | None,
) -> str:
    payload = {
        "tenant_id": str(tenant_id.value),
        "actor": actor,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id is not None else "",
        "before": before,
        "after": after,
        "created_at": created_at.isoformat() if created_at is not None else "",
        "prev_hash": prev_hash or "",
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def compute_event_hash(
    *,
    tenant_id: TenantId,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    before: dict[str, object] | None = None,
    after: dict[str, object] | None = None,
    created_at: datetime | None = None,
    prev_hash: str | None = None,
) -> str:
    """SHA-256 of the canonical event payload; over every field except itself."""
    payload = _canonical_payload(
        tenant_id=tenant_id,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        created_at=created_at,
        prev_hash=prev_hash,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_chain(events: Sequence[AuditEvent]) -> bool:
    """True if events form one intact chain in created_at order.

    Recomputes each event's hash from its stored fields and checks both the
    hash itself and the prev_hash linkage to the preceding event. Any edit,
    deletion, or reorder makes this False.
    """
    stamped: list[AuditEvent] = []
    for e in events:
        if e.created_at is not None:
            stamped.append(e)
    ordered = sorted(
        stamped,
        # `stamped` already excludes created_at is None, so the fallback is
        # unreachable — but keep it timezone-aware so that if it ever does
        # become reachable it sorts instead of raising on naive/aware compare.
        key=lambda e: (e.created_at or datetime.min.replace(tzinfo=UTC), e.id.value),
    )
    prev: str | None = None
    for event in ordered:
        created_at = event.created_at
        if created_at is None:
            return False
        expected = compute_event_hash(
            tenant_id=event.tenant_id,
            actor=event.actor,
            action=event.action,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            before=event.before,
            after=event.after,
            created_at=created_at,
            prev_hash=prev,
        )
        if event.prev_hash != prev or event.event_hash != expected:
            return False
        prev = expected
    return True
