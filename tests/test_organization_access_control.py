from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.access_control import OrganizationAccessGrant, can_access_organization, require_organization_access
from app.database import Base


@pytest.fixture
def access_db():
    # CI provides PostgreSQL; use a unique temporary schema-less test database URL.
    import os
    url = os.environ["TEST_DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.create_all(engine, tables=[OrganizationAccessGrant.__table__])
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        OrganizationAccessGrant.__table__.drop(engine, checkfirst=True)
        engine.dispose()


def test_admin_roles_have_tenant_wide_organization_access(access_db):
    for role in ("TENANT_OWNER", "TENANT_ADMIN"):
        context = SimpleNamespace(user_id="admin", tenant_role=role, is_platform_super_admin=False)
        assert can_access_organization(access_db, context, "org-1")
        assert can_access_organization(access_db, context, "org-1", write=True)


def test_grant_is_required_for_non_admin(access_db):
    context = SimpleNamespace(user_id="staff-1", tenant_role="STAFF", is_platform_super_admin=False)
    assert not can_access_organization(access_db, context, "org-1")
    access_db.add(OrganizationAccessGrant(
        id="grant-1", user_id="staff-1", organization_id="org-1",
        can_read=True, can_write=False, created_by="admin",
    ))
    access_db.commit()
    assert can_access_organization(access_db, context, "org-1")
    assert not can_access_organization(access_db, context, "org-1", write=True)


def test_inaccessible_organization_is_hidden(access_db):
    context = SimpleNamespace(user_id="viewer-1", tenant_role="VIEWER", is_platform_super_admin=False)
    with pytest.raises(HTTPException) as error:
        require_organization_access(access_db, context, "secret-org")
    assert error.value.status_code == 404
