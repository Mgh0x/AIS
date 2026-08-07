"""Model registry repository (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.application.ports import ModelRecord, ModelRegistryRepository
from scout.infrastructure.db import models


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

