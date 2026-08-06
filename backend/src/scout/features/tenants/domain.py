import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from scout.common.errors import ValidationDomainError
from scout.common.ids import new_id


class TenantStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SLUG_MAX_LENGTH = 64


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class Tenant:
    id: str
    slug: str
    name: str
    status: TenantStatus = TenantStatus.ACTIVE
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @classmethod
    def create(cls, slug: str, name: str) -> "Tenant":
        _validate_slug(slug)
        return cls(id=new_id(), slug=slug, name=name.strip())

    def suspend(self) -> "Tenant":
        if self.status is TenantStatus.SUSPENDED:
            raise ValidationDomainError("Tenant is already suspended.")
        return Tenant(
            id=self.id,
            slug=self.slug,
            name=self.name,
            status=TenantStatus.SUSPENDED,
            created_at=self.created_at,
            updated_at=_now(),
        )

    def resume(self) -> "Tenant":
        if self.status is TenantStatus.ACTIVE:
            raise ValidationDomainError("Tenant is already active.")
        return Tenant(
            id=self.id,
            slug=self.slug,
            name=self.name,
            status=TenantStatus.ACTIVE,
            created_at=self.created_at,
            updated_at=_now(),
        )


def _validate_slug(slug: str) -> None:
    if not slug or len(slug) > _SLUG_MAX_LENGTH:
        raise ValidationDomainError("Slug must be non-empty and at most 64 characters.")
    if not _SLUG_PATTERN.fullmatch(slug):
        raise ValidationDomainError(
            "Slug must be lowercase alphanumeric with single hyphens separating segments."
        )
