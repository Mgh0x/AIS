"""RBAC role hierarchy (FAZ 014)."""

from __future__ import annotations

import pytest

from scout.features.auth.roles import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_LEAD,
    ROLE_SCOUT,
    has_role,
)


def test_exact_role_granted() -> None:
    assert has_role([ROLE_SCOUT], ROLE_SCOUT)
    assert has_role([ROLE_ANALYST], ROLE_ANALYST)
    assert has_role([ROLE_LEAD], ROLE_LEAD)
    assert has_role([ROLE_ADMIN], ROLE_ADMIN)


def test_hierarchy_implies_lower_roles() -> None:
    assert has_role([ROLE_ANALYST], ROLE_SCOUT)
    assert has_role([ROLE_LEAD], ROLE_ANALYST)
    assert has_role([ROLE_LEAD], ROLE_SCOUT)
    assert has_role([ROLE_ADMIN], ROLE_LEAD)
    assert has_role([ROLE_ADMIN], ROLE_SCOUT)


def test_lower_role_never_granted_higher() -> None:
    assert not has_role([ROLE_SCOUT], ROLE_ANALYST)
    assert not has_role([ROLE_SCOUT], ROLE_ADMIN)
    assert not has_role([ROLE_ANALYST], ROLE_LEAD)
    assert not has_role([ROLE_LEAD], ROLE_ADMIN)


def test_unknown_user_role_cannot_escalate() -> None:
    assert not has_role(["super-admin"], ROLE_ADMIN)
    assert not has_role(["super-admin"], ROLE_ANALYST)


def test_unknown_required_role_matches_by_exact_membership_only() -> None:
    assert not has_role([], "future-role")
    assert not has_role([ROLE_ADMIN], "future-role")
    assert has_role(["future-role"], "future-role")


def test_empty_roles_deny_by_default() -> None:
    assert not has_role([], ROLE_SCOUT)
    assert not has_role([], ROLE_ADMIN)


@pytest.mark.parametrize(
    ("user_roles", "required", "expected"),
    [
        (["scout", "lead"], "lead", True),
        (["scout", "lead"], "admin", False),
        (["scout"], "scout", True),
        (["analyst"], "scout", True),
    ],
)
def test_combined_roles(user_roles: list[str], required: str, expected: bool) -> None:
    assert has_role(user_roles, required) is expected
