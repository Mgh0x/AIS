from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Request-scoped tenant identity resolved from the API layer."""

    tenant_id: str
    tenant_slug: str | None = None
    extras: dict[str, object] = field(default_factory=dict)
