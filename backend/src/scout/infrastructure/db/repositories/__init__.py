"""SQLAlchemy implementations of the repository ports.

Split by bounded context (ADR-023). This package was previously a single
1455-line module holding every repository for every context; importing from
``scout.infrastructure.db.repositories`` still works exactly as before
because every public name is re-exported here.

New repositories belong in the module for their context — add a new module
rather than growing an existing one, and re-export it below.
"""

from __future__ import annotations

from scout.infrastructure.db.repositories.clubs import SQLClubRepository
from scout.infrastructure.db.repositories.competitions import (
    SQLCompetitionRepository,
    SQLLeagueStrengthRepository,
)
from scout.infrastructure.db.repositories.decisions import SQLDecisionRepository
from scout.infrastructure.db.repositories.identity import SQLPlayerIdentityRepository
from scout.infrastructure.db.repositories.ingestion import SQLIngestionRepository
from scout.infrastructure.db.repositories.metrics import SQLMetricRepository
from scout.infrastructure.db.repositories.players import SQLPlayerRepository
from scout.infrastructure.db.repositories.provenance import SQLProvenanceRepository
from scout.infrastructure.db.repositories.reference import SQLReferenceDataRepository
from scout.infrastructure.db.repositories.registry import SQLModelRegistryRepository
from scout.infrastructure.db.repositories.roles import SQLRoleRepository

__all__ = [
    "SQLClubRepository",
    "SQLCompetitionRepository",
    "SQLDecisionRepository",
    "SQLIngestionRepository",
    "SQLLeagueStrengthRepository",
    "SQLMetricRepository",
    "SQLModelRegistryRepository",
    "SQLPlayerIdentityRepository",
    "SQLPlayerRepository",
    "SQLProvenanceRepository",
    "SQLReferenceDataRepository",
    "SQLRoleRepository",
]
