"""Platform authentication endpoints for tenant-scoped access tokens."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.platform_models import PlatformMembership, PlatformTenant, PlatformUser
from app.tenancy import issue_access_token, issue_platform_identity_token, platform_session

router = APIRouter(prefix="/auth", tags=["身份认证"])
_passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")


class TokenRequest(BaseModel):
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=72)
    tenant_slug: str = Field(min_length=3, max_length=63)


class PlatformIdentityTokenRequest(BaseModel):
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 1800
    tenant_id: str
    tenant_slug: str
    role: str


@router.post("/platform-token")
def create_platform_identity_token(payload: PlatformIdentityTokenRequest):
    """Authenticate an existing global account without asserting tenant membership."""
    username = payload.username
    password = payload.password
    db: Session = platform_session()
    try:
        user = db.query(PlatformUser).filter(PlatformUser.username == username).one_or_none()
        if not user or not user.is_active or not _passwords.verify(password, user.password_hash):
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        return {
            "access_token": issue_platform_identity_token(user.id),
            "token_type": "bearer",
            "expires_in": 600,
        }
    finally:
        db.close()


@router.post("/token", response_model=TokenResponse)
def create_token(payload: TokenRequest):
    db: Session = platform_session()
    try:
        user = db.query(PlatformUser).filter(
            PlatformUser.username == payload.username
        ).one_or_none()
        if not user or not user.is_active or not _passwords.verify(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        tenant = db.query(PlatformTenant).filter(
            PlatformTenant.slug == payload.tenant_slug
        ).one_or_none()
        if not tenant or tenant.status != "ACTIVE":
            raise HTTPException(status_code=403, detail="企业租户不存在或未启用")
        membership = db.query(PlatformMembership).filter(
            PlatformMembership.user_id == user.id,
            PlatformMembership.tenant_id == tenant.id,
            PlatformMembership.is_active.is_(True),
        ).one_or_none()
        if not membership and not user.is_platform_super_admin:
            raise HTTPException(status_code=403, detail="当前账号无权访问该企业")
        role = membership.role if membership else "PLATFORM_SUPER_ADMIN"
        return TokenResponse(
            access_token=issue_access_token(user.id, tenant.id),
            tenant_id=tenant.id, tenant_slug=tenant.slug, role=role,
        )
    finally:
        db.close()
