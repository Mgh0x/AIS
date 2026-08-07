"""Role repository (SQLAlchemy)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import RoleRepository
from scout.domain.roles.entities import (
    RequirementDirection,
    Role,
    RoleCategory,
    RoleRequirement,
)
from scout.infrastructure.db import models
from scout.shared import RoleId

_ROLE_CATEGORIES = {c.value: c for c in RoleCategory}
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


