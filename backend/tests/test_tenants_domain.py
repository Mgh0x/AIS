"""Tenant aggregate invariants (BC-1 domain)."""

from __future__ import annotations

import pytest

from scout.common.errors import ValidationDomainError
from scout.features.tenants.domain import Tenant, TenantStatus


def test_create_valid_slug() -> None:
    tenant = Tenant.create("acme-wanderers", "Acme Wanderers FC")
    assert tenant.slug == "acme-wanderers"
    assert tenant.status is TenantStatus.ACTIVE
    assert tenant.id


@pytest.mark.parametrize(
    "slug",
    ["", "Acme", "acme_", "acme--fc", "-acme", "acme-", "acme fc", "a" * 65],
)
def test_create_rejects_invalid_slugs(slug: str) -> None:
    with pytest.raises(ValidationDomainError):
        Tenant.create(slug, "Acme")


def test_create_strips_name() -> None:
    assert Tenant.create("acme", "  Acme  ").name == "Acme"


def test_suspend_and_resume_roundtrip() -> None:
    tenant = Tenant.create("acme", "Acme")
    suspended = tenant.suspend()
    assert suspended.status is TenantStatus.SUSPENDED
    assert suspended.id == tenant.id
    resumed = suspended.resume()
    assert resumed.status is TenantStatus.ACTIVE
    assert resumed.id == tenant.id


def test_suspend_already_suspended_rejected() -> None:
    tenant = Tenant.create("acme", "Acme").suspend()
    with pytest.raises(ValidationDomainError):
        tenant.suspend()


def test_resume_already_active_rejected() -> None:
    tenant = Tenant.create("acme", "Acme")
    with pytest.raises(ValidationDomainError):
        tenant.resume()
