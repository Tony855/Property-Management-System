import hashlib
import uuid

from passlib.context import CryptContext

from app.platform_models import (
    PlatformAuditLog, PlatformMemberInvitation, PlatformMembership,
    PlatformUser, SubscriptionPlan,
)
from app.tenancy import platform_session

_passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")
_PASSWORD = "CorrectHorseBatteryStaple2026!"


def _create_identity():
    user_id = str(uuid.uuid4())
    username = f"invite-{uuid.uuid4().hex[:12]}@example.test"
    db = platform_session()
    try:
        db.add(PlatformUser(
            id=user_id, username=username, password_hash=_passwords.hash(_PASSWORD),
            is_active=True, is_platform_super_admin=False,
        ))
        db.commit()
    finally:
        db.close()
    return user_id, username


def _delete_identity(user_id):
    db = platform_session()
    try:
        db.query(PlatformMemberInvitation).filter(
            PlatformMemberInvitation.accepted_by_user_id == user_id
        ).delete(synchronize_session=False)
        db.query(PlatformMembership).filter_by(user_id=user_id).delete(synchronize_session=False)
        db.query(PlatformAuditLog).filter_by(actor_user_id=user_id).delete(synchronize_session=False)
        db.query(PlatformUser).filter_by(id=user_id).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _platform_token(client, username):
    response = client.post("/auth/platform-token", json={
        "username": username, "password": _PASSWORD,
    })
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_existing_identity_invitation_is_verified_single_use_and_audited(client):
    user_id, username = _create_identity()
    try:
        # Knowing an existing username is not enough to create a membership.
        blocked = client.post("/tenant/members", json={
            "username": username, "password": _PASSWORD, "role": "STAFF",
        })
        assert blocked.status_code == 409

        created = client.post("/tenant/members/invitations", json={
            "username": username, "role": "STAFF", "expires_in_hours": 24,
        })
        assert created.status_code == 201, created.text
        invite = created.json()
        raw_token = invite["invitation_token"]
        assert len(raw_token) >= 32

        db = platform_session()
        try:
            stored = db.get(PlatformMemberInvitation, invite["id"])
            assert stored.token_hash == hashlib.sha256(raw_token.encode()).hexdigest()
            assert stored.token_hash != raw_token
        finally:
            db.close()

        # A tenant-scoped token cannot substitute for the separate identity proof.
        no_auth = client.post(f"/tenant/members/invitations/{invite['id']}/accept",
                              json={"token": raw_token})
        assert no_auth.status_code == 401

        identity_token = _platform_token(client, username)
        accepted = client.post(
            f"/tenant/members/invitations/{invite['id']}/accept",
            json={"token": raw_token},
            headers={"Authorization": f"Bearer {identity_token}"},
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["role"] == "STAFF"
        assert accepted.json()["invitation_status"] == "ACCEPTED"

        replay = client.post(
            f"/tenant/members/invitations/{invite['id']}/accept",
            json={"token": raw_token},
            headers={"Authorization": f"Bearer {identity_token}"},
        )
        assert replay.status_code == 409

        db = platform_session()
        try:
            membership = db.query(PlatformMembership).filter_by(
                user_id=user_id, tenant_id="test-tenant"
            ).one()
            assert membership.is_active is True
            assert membership.role == "STAFF"
            actions = db.query(PlatformAuditLog.action).filter(
                PlatformAuditLog.entity_id == invite["id"]
            ).all()
            assert {row[0] for row in actions} >= {
                "TENANT_INVITATION_CREATED", "TENANT_INVITATION_ACCEPTED"
            }
        finally:
            db.close()
    finally:
        _delete_identity(user_id)


def test_invitation_rejects_wrong_authenticated_identity(client):
    invited_id, invited_username = _create_identity()
    other_id, other_username = _create_identity()
    try:
        created = client.post("/tenant/members/invitations", json={
            "username": invited_username, "role": "VIEWER",
        })
        assert created.status_code == 201, created.text
        invite = created.json()
        other_token = _platform_token(client, other_username)
        rejected = client.post(
            f"/tenant/members/invitations/{invite['id']}/accept",
            json={"token": invite["invitation_token"]},
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert rejected.status_code == 403
        db = platform_session()
        try:
            stored = db.get(PlatformMemberInvitation, invite["id"])
            assert stored.status == "PENDING"
            assert db.query(PlatformMembership).filter_by(
                user_id=other_id, tenant_id="test-tenant"
            ).count() == 0
        finally:
            db.close()
    finally:
        _delete_identity(invited_id)
        _delete_identity(other_id)


def test_invitation_revocation_and_duplicate_pending_protection(client):
    user_id, username = _create_identity()
    try:
        created = client.post("/tenant/members/invitations", json={
            "username": username, "role": "VIEWER",
        })
        assert created.status_code == 201, created.text
        invite = created.json()
        duplicate = client.post("/tenant/members/invitations", json={
            "username": username, "role": "STAFF",
        })
        assert duplicate.status_code == 409
        revoked = client.post(f"/tenant/members/invitations/{invite['id']}/revoke")
        assert revoked.status_code == 200
        assert revoked.json()["status"] == "REVOKED"
        identity_token = _platform_token(client, username)
        rejected = client.post(
            f"/tenant/members/invitations/{invite['id']}/accept",
            json={"token": invite["invitation_token"]},
            headers={"Authorization": f"Bearer {identity_token}"},
        )
        assert rejected.status_code == 409
    finally:
        _delete_identity(user_id)


def test_invitation_acceptance_enforces_user_quota(client):
    user_id, username = _create_identity()
    try:
        created = client.post("/tenant/members/invitations", json={
            "username": username, "role": "STAFF",
        })
        assert created.status_code == 201, created.text
        invite = created.json()
        db = platform_session()
        try:
            plan = db.query(SubscriptionPlan).join(
                __import__("app.platform_models", fromlist=["PlatformSubscription"]).PlatformSubscription,
                SubscriptionPlan.id == __import__("app.platform_models", fromlist=["PlatformSubscription"]).PlatformSubscription.plan_id,
            ).filter(
                __import__("app.platform_models", fromlist=["PlatformSubscription"]).PlatformSubscription.tenant_id == "test-tenant"
            ).one()
            plan.max_users = 0
            db.commit()
        finally:
            db.close()
        identity_token = _platform_token(client, username)
        blocked = client.post(
            f"/tenant/members/invitations/{invite['id']}/accept",
            json={"token": invite["invitation_token"]},
            headers={"Authorization": f"Bearer {identity_token}"},
        )
        assert blocked.status_code == 409
        assert blocked.json()["detail"]["code"] == "PLAN_QUOTA_EXCEEDED"
    finally:
        _delete_identity(user_id)
