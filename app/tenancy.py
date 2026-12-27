"""Trusted tenant identity and bounded database-per-tenant session management.

Tenant selection is taken only from a signed access token and revalidated against
the platform registry on every request. Client-supplied tenant headers/query/body
fields are never used for routing.
"""
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import create_engine, event

from app.postgresql import require_postgresql_18
from sqlalchemy.orm import Session, sessionmaker

from app.platform_database import create_platform_engine
from app.platform_models import PlatformMembership, PlatformTenant, PlatformUser
from app.tenant_provisioning import build_tenant_database_url, derive_tenant_password

ALGORITHM = "HS256"
MAX_TENANT_ENGINES = max(1, int(os.getenv("EPMS_TENANT_ENGINE_CACHE_SIZE", "8")))
_bearer = HTTPBearer(auto_error=False)
_lock = threading.RLock()
_engines: OrderedDict[str, tuple[object, sessionmaker]] = OrderedDict()
_platform_engine = None
_platform_factory = None


@dataclass(frozen=True)
class TenantContext:
    user_id: str
    tenant_id: str
    tenant_slug: str
    tenant_role: str
    is_platform_super_admin: bool


def _jwt_secret() -> str:
    value = os.getenv("EPMS_JWT_SECRET_KEY", "")
    if len(value.encode("utf-8")) < 32:
        raise RuntimeError("EPMS_JWT_SECRET_KEY must contain at least 32 bytes")
    return value


def issue_access_token(user_id: str, tenant_id: str, expires_minutes: int = 30) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": user_id, "tenant_id": tenant_id, "iat": now,
         "exp": now + timedelta(minutes=expires_minutes)},
        _jwt_secret(), algorithm=ALGORITHM,
    )


def platform_session() -> Session:
    global _platform_engine, _platform_factory
    with _lock:
        if _platform_factory is None:
            _platform_engine = create_platform_engine()
            _platform_factory = sessionmaker(
                bind=_platform_engine, autoflush=False, autocommit=False,
                expire_on_commit=False,
            )
        factory = _platform_factory
    return factory()


def resolve_tenant_context(token: str, db: Session) -> TenantContext:
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        tenant_id = payload.get("tenant_id")
        if not user_id or not tenant_id:
            raise ValueError("missing claims")
    except (JWTError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token",
                            headers={"WWW-Authenticate": "Bearer"}) from exc

    user = db.get(PlatformUser, user_id)
    tenant = db.get(PlatformTenant, tenant_id)
    if not user or not user.is_active or not tenant or tenant.status != "ACTIVE":
        raise HTTPException(status_code=403, detail="User or tenant is inactive")

    membership = db.query(PlatformMembership).filter(
        PlatformMembership.user_id == user_id,
        PlatformMembership.tenant_id == tenant_id,
        PlatformMembership.is_active.is_(True),
    ).one_or_none()
    if not membership and not user.is_platform_super_admin:
        raise HTTPException(status_code=403, detail="User is not a member of this tenant")

    return TenantContext(
        user_id=user.id, tenant_id=tenant.id, tenant_slug=tenant.slug,
        tenant_role=membership.role if membership else "PLATFORM_SUPER_ADMIN",
        is_platform_super_admin=bool(user.is_platform_super_admin),
    )


def get_tenant_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer access token required",
                            headers={"WWW-Authenticate": "Bearer"})
    db = platform_session()
    try:
        yield resolve_tenant_context(credentials.credentials, db)
    finally:
        db.close()


def _tenant_session_factory(tenant: PlatformTenant):
    """Return a bounded-cache Session factory, evicting/disposal of least-recently-used pools."""
    with _lock:
        cached = _engines.get(tenant.id)
        if cached:
            _engines.move_to_end(tenant.id)
            return cached[1]

        master_key = os.getenv("EPMS_TENANT_SECRET_KEY", "")
        password = derive_tenant_password(tenant.id, master_key)
        # Use the API's ordinary DB URL only as a host/port template. The API
        # never receives the CREATEROLE/CREATEDB provisioner credentials.
        database_template = os.getenv("DATABASE_URL")
        if not database_template:
            raise RuntimeError("DATABASE_URL is required for tenant database routing")
        url = build_tenant_database_url(
            database_template, tenant.database_name, tenant.database_role, password
        )
        engine = create_engine(
            url, pool_pre_ping=True, pool_recycle=1800,
            pool_size=max(1, int(os.getenv("EPMS_TENANT_POOL_SIZE", "2"))),
            max_overflow=max(0, int(os.getenv("EPMS_TENANT_MAX_OVERFLOW", "0"))),
            pool_timeout=30,
        )
        event.listen(engine, "engine_connect", require_postgresql_18)
        factory = sessionmaker(
            bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        _engines[tenant.id] = (engine, factory)
        while len(_engines) > MAX_TENANT_ENGINES:
            _, (old_engine, _) = _engines.popitem(last=False)
            old_engine.dispose()
        return factory


def enforce_tenant_role(context: TenantContext, method: str, path: str) -> None:
    """Apply a deny-by-default write policy to every tenant business endpoint."""
    if context.is_platform_super_admin:
        return
    method = method.upper()
    if method in {"GET", "HEAD", "OPTIONS"}:
        return
    role = context.tenant_role
    allowed = {"TENANT_OWNER", "TENANT_ADMIN", "PROPERTY_MANAGER", "STAFF"}
    sensitive_write = (
        path.startswith("/payments")
        or path.startswith("/invoices")
        or path.startswith("/headcount-billing")
        or path.startswith("/finance/bank-statements")
        or path.startswith("/finance/bank-statement-lines")
        or (path.startswith("/broadband/subscriptions") and method not in {"GET", "HEAD", "OPTIONS"})
        or path.startswith("/access/credentials")
    )
    if sensitive_write:
        allowed = {"TENANT_OWNER", "TENANT_ADMIN", "PROPERTY_MANAGER"}
    if "/access-grants" in path:
        allowed = {"TENANT_OWNER", "TENANT_ADMIN"}
    if method == "POST" and path.rstrip("/") == "/organizations":
        allowed = {"TENANT_OWNER", "TENANT_ADMIN"}
    if role not in allowed:
        raise HTTPException(status_code=403, detail="Insufficient tenant role for this operation")


def get_tenant_db(
    request: Request,
    context: TenantContext = Depends(get_tenant_context),
):
    enforce_tenant_role(context, request.method, request.url.path)
    platform_db = platform_session()
    tenant_db = None
    try:
        tenant = platform_db.get(PlatformTenant, context.tenant_id)
        if not tenant or tenant.status != "ACTIVE":
            raise HTTPException(status_code=403, detail="Tenant is not active")
        factory = _tenant_session_factory(tenant)
        tenant_db = factory()
        yield tenant_db
    finally:
        if tenant_db is not None:
            tenant_db.close()
        platform_db.close()


def dispose_platform_engine() -> None:
    """Dispose the lazily-created control-plane engine during graceful shutdown."""
    global _platform_engine, _platform_factory
    with _lock:
        if _platform_engine is not None:
            _platform_engine.dispose()
        _platform_engine = None
        _platform_factory = None


def dispose_tenant_engines() -> None:
    """Dispose all tenant pools; intended for graceful application shutdown and tests."""
    with _lock:
        while _engines:
            _, (engine, _) = _engines.popitem(last=False)
            engine.dispose()



@dataclass(frozen=True)
class PlatformIdentity:
    """Authenticated global identity that is not yet bound to a selected tenant."""
    user_id: str
    username: str


def issue_platform_identity_token(user_id: str, expires_minutes: int = 10) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": user_id, "purpose": "platform_identity", "iat": now,
         "exp": now + timedelta(minutes=expires_minutes)},
        _jwt_secret(), algorithm=ALGORITHM,
    )


def resolve_platform_identity(token: str, db: Session) -> PlatformIdentity:
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id or payload.get("purpose") != "platform_identity" or payload.get("tenant_id"):
            raise ValueError("not a platform identity token")
    except (JWTError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=401, detail="Valid platform identity token required",
                            headers={"WWW-Authenticate": "Bearer"}) from exc
    user = db.get(PlatformUser, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=403, detail="Platform identity is inactive")
    return PlatformIdentity(user_id=user.id, username=user.username)


_identity_bearer = HTTPBearer(auto_error=False)


def get_platform_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(_identity_bearer),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Platform identity Bearer token required",
                            headers={"WWW-Authenticate": "Bearer"})
    db = platform_session()
    try:
        yield resolve_platform_identity(credentials.credentials, db)
    finally:
        db.close()
