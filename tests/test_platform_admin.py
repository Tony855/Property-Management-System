import uuid

from app.platform_models import (
    PlatformAuditLog, PlatformSubscription, PlatformTenant, PlatformUser,
)
from app.tenancy import PlatformIdentity, get_platform_identity, platform_session


def _admin_identity():
    db = platform_session()
    try:
        user = db.get(PlatformUser, "test-user")
        user.is_platform_super_admin = True
        db.commit()
        return PlatformIdentity(user_id=user.id, username=user.username)
    finally:
        db.close()


def _tenant(status="ACTIVE", slug=None):
    db = platform_session()
    tenant_id = uuid.uuid4().hex
    slug = slug or f"admin-{tenant_id[:12]}"
    try:
        db.add(PlatformTenant(
            id=tenant_id, slug=slug, display_name="Admin Test Tenant",
            database_name=f"epms_{tenant_id[:12]}",
            database_role=f"epms_{tenant_id[:12]}",
            status=status,
        ))
        db.commit()
    finally:
        db.close()
    return tenant_id


def _cleanup_tenant(tenant_id):
    """Remove disposable test tenant data without mutating immutable audit history."""
    db = platform_session()
    try:
        # PlatformAuditLog is append-only and protected by a PostgreSQL trigger.
        # Its tenant_id is intentionally retained as historical context and is
        # not a foreign key, so test cleanup must never DELETE audit rows.
        db.query(PlatformSubscription).filter_by(tenant_id=tenant_id).delete(
            synchronize_session=False
        )
        db.flush()
        db.query(PlatformTenant).filter_by(id=tenant_id).delete(
            synchronize_session=False
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def test_platform_admin_endpoints_reject_non_super_admin(client):
    from app.main import app
    from app.tenancy import PlatformIdentity
    app.dependency_overrides[get_platform_identity] = lambda: PlatformIdentity(
        user_id="test-user", username="ordinary-user"
    )
    response = client.get("/platform/admin/overview")
    assert response.status_code == 403
    app.dependency_overrides.pop(get_platform_identity, None)


def test_platform_admin_overview_and_tenant_search(client):
    identity = _admin_identity()
    app = __import__("app.main", fromlist=["app"]).app
    app.dependency_overrides[get_platform_identity] = lambda: identity
    tenant_id = _tenant(slug=f"admin-search-{uuid.uuid4().hex[:8]}")
    try:
        overview = client.get("/platform/admin/overview")
        assert overview.status_code == 200, overview.text
        assert overview.json()["tenants_total"] >= 2
        listed = client.get("/platform/admin/tenants", params={"q": "admin-search"})
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["id"] == tenant_id
        detail = client.get(f"/platform/admin/tenants/{tenant_id}")
        assert detail.status_code == 200
        assert detail.json()["status"] == "ACTIVE"
    finally:
        _cleanup_tenant(tenant_id)
        app.dependency_overrides.pop(get_platform_identity, None)


def test_platform_admin_can_suspend_tenant_and_audit_change(client):
    identity = _admin_identity()
    app = __import__("app.main", fromlist=["app"]).app
    app.dependency_overrides[get_platform_identity] = lambda: identity
    tenant_id = _tenant()
    try:
        response = client.patch(f"/platform/admin/tenants/{tenant_id}/status", json={
            "status": "SUSPENDED", "reason": "经核实的安全事件",
        })
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "SUSPENDED"
        logs = client.get("/platform/admin/audit-logs", params={"tenant_id": tenant_id})
        assert logs.status_code == 200
        assert any(
            row["action"] == "PLATFORM_TENANT_STATUS_CHANGED"
            and row["new_state"] == "SUSPENDED"
            for row in logs.json()["items"]
        )
    finally:
        _cleanup_tenant(tenant_id)
        app.dependency_overrides.pop(get_platform_identity, None)


def test_platform_admin_cannot_activate_tenant_without_eligible_subscription(client):
    identity = _admin_identity()
    app = __import__("app.main", fromlist=["app"]).app
    app.dependency_overrides[get_platform_identity] = lambda: identity
    tenant_id = _tenant(status="SUSPENDED")
    try:
        response = client.patch(f"/platform/admin/tenants/{tenant_id}/status", json={
            "status": "ACTIVE", "reason": "测试恢复",
        })
        assert response.status_code == 409
        assert "有效订阅" in response.json()["detail"]
        db = platform_session()
        try:
            assert db.get(PlatformTenant, tenant_id).status == "SUSPENDED"
        finally:
            db.close()
    finally:
        _cleanup_tenant(tenant_id)
        app.dependency_overrides.pop(get_platform_identity, None)


def test_platform_admin_cannot_change_provisioning_tenant_state(client):
    identity = _admin_identity()
    app = __import__("app.main", fromlist=["app"]).app
    app.dependency_overrides[get_platform_identity] = lambda: identity
    tenant_id = _tenant(status="PROVISIONING")
    try:
        response = client.patch(f"/platform/admin/tenants/{tenant_id}/status", json={
            "status": "ACTIVE", "reason": "不允许跳过部署流程",
        })
        assert response.status_code == 409
    finally:
        _cleanup_tenant(tenant_id)
        app.dependency_overrides.pop(get_platform_identity, None)



def test_platform_admin_can_reactivate_tenant_with_eligible_subscription(client):
    from datetime import date, datetime, timezone
    from app.platform_models import SubscriptionPlan
    identity = _admin_identity()
    app = __import__("app.main", fromlist=["app"]).app
    app.dependency_overrides[get_platform_identity] = lambda: identity
    tenant_id = _tenant(status="SUSPENDED")
    db = platform_session()
    try:
        source = db.query(PlatformSubscription).filter_by(tenant_id="test-tenant").one()
        db.add(PlatformSubscription(
            id=uuid.uuid4().hex, tenant_id=tenant_id, plan_id=source.plan_id,
            status="ACTIVE", billing_cycle="MONTHLY",
            started_at=datetime.now(timezone.utc),
            current_period_start=date(2026, 1, 1),
            current_period_end=date(2027, 1, 1), grace_days=7,
        ))
        db.commit()
    finally:
        db.close()
    try:
        response = client.patch(f"/platform/admin/tenants/{tenant_id}/status", json={
            "status": "ACTIVE", "reason": "已恢复有效订阅并完成复核",
        })
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "ACTIVE"
    finally:
        _cleanup_tenant(tenant_id)
        app.dependency_overrides.pop(get_platform_identity, None)


def test_platform_admin_rejects_blank_reason(client):
    identity = _admin_identity()
    app = __import__("app.main", fromlist=["app"]).app
    app.dependency_overrides[get_platform_identity] = lambda: identity
    tenant_id = _tenant()
    try:
        response = client.patch(f"/platform/admin/tenants/{tenant_id}/status", json={
            "status": "SUSPENDED", "reason": "   ",
        })
        assert response.status_code == 422
    finally:
        _cleanup_tenant(tenant_id)
        app.dependency_overrides.pop(get_platform_identity, None)
