"""Tenant resource quota enforcement backed by the platform control database."""
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select

from app.platform_models import PlatformSubscription, SubscriptionPlan
from app.tenancy import TenantContext, platform_session


QUOTA_FIELDS = {
    "units": "max_units",
    "buildings": "max_buildings",
}


@dataclass
class QuotaReservation:
    session: object
    limit: int
    resource: str

    def close(self, *, commit: bool):
        try:
            if commit:
                self.session.commit()
            else:
                self.session.rollback()
        finally:
            self.session.close()


def acquire_tenant_quota(context: TenantContext, resource: str) -> QuotaReservation:
    """Lock the live subscription row until the tenant write commits.

    All quota-limited resource creation for a tenant serializes on this row,
    preventing concurrent requests from both observing the same free slot.
    """
    field = QUOTA_FIELDS.get(resource)
    if field is None:
        raise ValueError(f"Unsupported quota resource: {resource}")

    session = platform_session()
    try:
        subscription = session.execute(
            select(PlatformSubscription)
            .where(
                PlatformSubscription.tenant_id == context.tenant_id,
                PlatformSubscription.status.in_(
                    ("TRIAL", "ACTIVE", "PAST_DUE", "GRACE_PERIOD")
                ),
            )
            .with_for_update()
        ).scalar_one_or_none()
        if subscription is None:
            raise HTTPException(
                status_code=403,
                detail="当前租户没有有效的平台订阅，无法创建资源",
            )
        plan = session.get(SubscriptionPlan, subscription.plan_id)
        if plan is None:
            raise HTTPException(status_code=503, detail="订阅套餐配置缺失")
        return QuotaReservation(session=session, limit=int(getattr(plan, field)), resource=resource)
    except Exception:
        session.rollback()
        session.close()
        raise


def ensure_quota_available(reservation: QuotaReservation, current_count: int) -> None:
    if current_count >= reservation.limit:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "PLAN_QUOTA_EXCEEDED",
                "resource": reservation.resource,
                "limit": reservation.limit,
                "current": current_count,
                "message": f"已达到套餐的{reservation.resource}数量上限，请升级套餐",
            },
        )
