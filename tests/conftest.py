import os
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg2://pms:pms_change_me@localhost:5432/pms_test")
if not TEST_DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
    raise RuntimeError("TEST_DATABASE_URL must point to PostgreSQL")
if "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1].split("?", 1)[0].lower():
    raise RuntimeError("Refusing to run tests against a database without 'test' in its name")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db, platform_session
from app.platform_models import (
    PlatformTenant, PlatformSubscription, SubscriptionPlan, PlatformDevice,
    PlatformMemberInvitation, PlatformMembership, PlatformUser,
)
from app.main import app


@pytest.fixture(scope="function")
def client():
    # CI applies Alembic before tests. Keep the migrated schema intact and isolate
    # each test with an outer transaction; request-level commits use savepoints.
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    connection = engine.connect()
    outer_transaction = connection.begin()
    TestingSessionLocal = sessionmaker(
        bind=connection,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    tenant_id = "test-tenant"
    plan_id = str(uuid.uuid4())
    subscription_id = str(uuid.uuid4())
    platform_db = platform_session()
    try:
        platform_db.add(PlatformUser(
            id="test-user", username=f"fixture-{uuid.uuid4().hex[:12]}",
            password_hash="test-fixture-only", is_active=True,
            is_platform_super_admin=False,
        ))
        platform_db.add(PlatformTenant(
            id=tenant_id, slug="test-tenant", display_name="Test Tenant",
            database_name="epms_test_tenant", database_role="epms_test_tenant",
            status="ACTIVE",
        ))
        # Explicitly flush referenced rows before inserting dependent records.
        # The fixture uses independent ORM models without relationship() mappings.
        platform_db.flush()
        platform_db.add(SubscriptionPlan(
            id=plan_id, code=f"test-{uuid.uuid4().hex[:12]}", name="Test Plan",
            monthly_price=10, annual_discount_percent=0, max_units=10000,
            max_buildings=10000, max_users=10000, max_devices=10000, is_active=True,
        ))
        platform_db.flush()
        platform_db.add(PlatformSubscription(
            id=subscription_id, tenant_id=tenant_id, plan_id=plan_id,
            status="ACTIVE", billing_cycle="MONTHLY",
            started_at=datetime.now(timezone.utc), current_period_start=date(2026, 1, 1),
            current_period_end=date(2027, 1, 1), grace_days=7,
        ))
        platform_db.commit()
    except Exception:
        platform_db.rollback()
        raise
    finally:
        platform_db.close()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_tenant_context():
        return TenantContext(
            user_id="test-user",
            tenant_id=tenant_id,
            tenant_slug="test",
            tenant_role="TENANT_OWNER",
            is_platform_super_admin=False,
        )

    app.dependency_overrides[get_tenant_db] = override_get_db
    app.dependency_overrides[get_tenant_context] = override_get_tenant_context
    from fastapi.testclient import TestClient
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        outer_transaction.rollback()
        connection.close()
        engine.dispose()
        cleanup = platform_session()
        try:
            cleanup.query(PlatformMemberInvitation).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(PlatformMembership).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(PlatformDevice).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(PlatformSubscription).filter_by(id=subscription_id).delete()
            cleanup.query(SubscriptionPlan).filter_by(id=plan_id).delete()
            cleanup.query(PlatformTenant).filter_by(id=tenant_id).delete()
            cleanup.query(PlatformUser).filter_by(id="test-user").delete()
            cleanup.commit()
        finally:
            cleanup.close()
