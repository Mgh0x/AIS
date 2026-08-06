"""Canonical RBAC roles and the authorization predicate (FAZ 014).

Single source of truth for role names and their rank. Roles form a strict
hierarchy — ``scout < analyst < lead < admin`` — and holding a role implicitly
grants every role below it (hierarchy inheritance). Checking is
deny-by-default: an unknown user role can never authorize; an unknown required
role is authorized only by exact membership (so future names stay explicit).
"""

from __future__ import annotations

ROLE_SCOUT = "scout"
ROLE_ANALYST = "analyst"
ROLE_LEAD = "lead"
ROLE_ADMIN = "admin"
ROLE_PLATFORM_ADMIN = "platform_admin"

KNOWN_ROLES: tuple[str, ...] = (
    ROLE_SCOUT,
    ROLE_ANALYST,
    ROLE_LEAD,
    ROLE_ADMIN,
    ROLE_PLATFORM_ADMIN,
)

_ROLE_RANK: dict[str, int] = {
    ROLE_SCOUT: 0,
    ROLE_ANALYST: 1,
    ROLE_LEAD: 2,
    ROLE_ADMIN: 3,
}


def has_role(user_roles: list[str], required: str) -> bool:
    """Hierarchy-aware check; True if the user holds ``required`` or above.

    ``required`` roles outside the known hierarchy match by exact membership
    only, so today's constants stay authoritative and unknown names cannot be
    forged into broader grants than the issuer produced.
    """
    if required not in _ROLE_RANK:
        return required in user_roles
    required_rank = _ROLE_RANK[required]
    return any(_ROLE_RANK.get(role, -1) >= required_rank for role in user_roles)
