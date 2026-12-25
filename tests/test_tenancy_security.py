import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from jose import jwt

from app import tenancy


def test_access_token_contains_signed_user_and_tenant_claims(monkeypatch):
    secret = "s" * 48
    monkeypatch.setenv("EPMS_JWT_SECRET_KEY", secret)
    user_id, tenant_id = str(uuid.uuid4()), str(uuid.uuid4())
    token = tenancy.issue_access_token(user_id, tenant_id)
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    assert payload["sub"] == user_id
    assert payload["tenant_id"] == tenant_id
    assert payload["exp"] > payload["iat"]


def test_short_jwt_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("EPMS_JWT_SECRET_KEY", "too-short")
    with pytest.raises(RuntimeError, match="at least 32 bytes"):
        tenancy.issue_access_token("user", "tenant")


def test_tampered_token_is_rejected_before_database_lookup(monkeypatch):
    monkeypatch.setenv("EPMS_JWT_SECRET_KEY", "s" * 48)
    token = tenancy.issue_access_token("user", "tenant") + "tampered"
    class NoLookup:
        def get(self, *_args):
            raise AssertionError("database lookup must not happen for invalid signature")
    with pytest.raises(HTTPException) as error:
        tenancy.resolve_tenant_context(token, NoLookup())
    assert error.value.status_code == 401


def test_inactive_tenant_is_denied_even_for_valid_token(monkeypatch):
    monkeypatch.setenv("EPMS_JWT_SECRET_KEY", "s" * 48)
    user_id, tenant_id = str(uuid.uuid4()), str(uuid.uuid4())
    token = tenancy.issue_access_token(user_id, tenant_id)

    class FakeDB:
        def get(self, model, _identity):
            if model.__name__ == "PlatformUser":
                return SimpleNamespace(id=user_id, is_active=True, is_platform_super_admin=True)
            return SimpleNamespace(id=tenant_id, slug="blocked", status="SUSPENDED")

    with pytest.raises(HTTPException) as error:
        tenancy.resolve_tenant_context(token, FakeDB())
    assert error.value.status_code == 403


def test_tenant_engine_cache_is_bounded_and_disposes_evicted_pool(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://default:secret@db:5432/bootstrap")
    monkeypatch.setenv("EPMS_TENANT_SECRET_KEY", "ab" * 32)
    monkeypatch.setattr(tenancy, "MAX_TENANT_ENGINES", 2)
    created = []

    class FakeEngine:
        def __init__(self):
            self.disposed = False
        def dispose(self):
            self.disposed = True

    def fake_engine(*_args, **_kwargs):
        engine = FakeEngine()
        created.append(engine)
        return engine

    monkeypatch.setattr(tenancy, "create_engine", fake_engine)
    monkeypatch.setattr(tenancy.event, "listen", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(tenancy, "sessionmaker", lambda **_kwargs: (lambda: None))
    tenancy.dispose_tenant_engines()
    try:
        for index in range(3):
            tenant = SimpleNamespace(
                id=str(uuid.uuid4()), database_name=f"tenant_{index}",
                database_role=f"role_{index}",
            )
            tenancy._tenant_session_factory(tenant)
        assert len(tenancy._engines) == 2
        assert created[0].disposed is True
        assert created[1].disposed is False
        assert created[2].disposed is False
    finally:
        tenancy.dispose_tenant_engines()


def test_user_without_tenant_membership_is_denied(monkeypatch):
    monkeypatch.setenv("EPMS_JWT_SECRET_KEY", "s" * 48)
    user_id, tenant_id = str(uuid.uuid4()), str(uuid.uuid4())
    token = tenancy.issue_access_token(user_id, tenant_id)

    class FakeQuery:
        def filter(self, *_args):
            return self
        def one_or_none(self):
            return None

    class FakeDB:
        def get(self, model, _identity):
            if model.__name__ == "PlatformUser":
                return SimpleNamespace(id=user_id, is_active=True, is_platform_super_admin=False)
            return SimpleNamespace(id=tenant_id, slug="tenant-a", status="ACTIVE")
        def query(self, _model):
            return FakeQuery()

    with pytest.raises(HTTPException) as error:
        tenancy.resolve_tenant_context(token, FakeDB())
    assert error.value.status_code == 403


def test_membership_context_is_bound_to_signed_tenant_claim(monkeypatch):
    monkeypatch.setenv("EPMS_JWT_SECRET_KEY", "s" * 48)
    user_id, tenant_id = str(uuid.uuid4()), str(uuid.uuid4())
    token = tenancy.issue_access_token(user_id, tenant_id)

    class FakeQuery:
        def filter(self, *_args):
            return self
        def one_or_none(self):
            return SimpleNamespace(role="TENANT_ADMIN", is_active=True)

    class FakeDB:
        def get(self, model, _identity):
            if model.__name__ == "PlatformUser":
                return SimpleNamespace(id=user_id, is_active=True, is_platform_super_admin=False)
            return SimpleNamespace(id=tenant_id, slug="tenant-a", status="ACTIVE")
        def query(self, _model):
            return FakeQuery()

    context = tenancy.resolve_tenant_context(token, FakeDB())
    assert context.user_id == user_id
    assert context.tenant_id == tenant_id
    assert context.tenant_role == "TENANT_ADMIN"
