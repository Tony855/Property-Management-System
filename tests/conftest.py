import os
import sys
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
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db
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

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_tenant_context():
        return TenantContext(
            user_id="test-user",
            tenant_id="test-tenant",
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
