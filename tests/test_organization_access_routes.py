from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.tenancy import enforce_tenant_role


ROOT = Path(__file__).resolve().parents[1]


def ctx(role):
    return SimpleNamespace(tenant_role=role, is_platform_super_admin=False)


@pytest.mark.parametrize("role", ["STAFF", "VIEWER", "PROPERTY_MANAGER"])
def test_only_tenant_admins_can_manage_organization_grants(role):
    with pytest.raises(HTTPException) as error:
        enforce_tenant_role(ctx(role), "POST", "/organizations/org-1/access-grants")
    assert error.value.status_code == 403


@pytest.mark.parametrize("role", ["TENANT_OWNER", "TENANT_ADMIN"])
def test_tenant_admins_can_manage_organization_grants(role):
    enforce_tenant_role(ctx(role), "POST", "/organizations/org-1/access-grants")


def test_only_tenant_admins_can_create_organizations(role="STAFF"):
    with pytest.raises(HTTPException) as error:
        enforce_tenant_role(ctx(role), "POST", "/organizations")
    assert error.value.status_code == 403


def test_organization_and_room_routes_use_scope_helpers():
    organization_source = (ROOT / "app/routers/organizations.py").read_text(encoding="utf-8")
    room_source = (ROOT / "app/routers/rooms.py").read_text(encoding="utf-8")
    assert "accessible_organization_ids" in organization_source
    assert "require_organization_access" in organization_source
    assert "accessible_organization_ids" in room_source
    assert "require_organization_access" in room_source


def test_migration_is_chained_after_initial_postgresql_schema():
    migration = (ROOT / "alembic/versions/0002_organization_access_control.py").read_text(encoding="utf-8")
    assert 'down_revision = "0001_initial_postgresql"' in migration
    assert 'op.create_table("organization_access_grants"' in migration
    assert 'op.create_table("security_audit_events"' in migration
