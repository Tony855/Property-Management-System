import hashlib
from datetime import datetime, timedelta, timezone

from app.platform_models import PlatformDevice
from app.tenancy import TenantContext, get_tenant_context, platform_session
from app.main import app


def _register_device(client, uid="heartbeat-sensor-001"):
    response = client.post("/tenant/devices", json={
        "device_uid": uid, "device_type": "SENSOR", "name": "Heartbeat sensor",
    })
    assert response.status_code == 201, response.text
    assert response.json().get("device_api_key")
    return response.json()


def _platform_device(device_id):
    db = platform_session()
    try:
        return db.get(PlatformDevice, device_id)
    finally:
        db.close()


def test_device_registration_issues_one_time_key_and_heartbeat_updates_presence(client):
    created = _register_device(client)
    raw_key = created["device_api_key"]
    assert created["has_device_key"] is True
    assert created["api_key_version"] == 1
    assert "api_key_hash" not in created

    stored = _platform_device(created["id"])
    assert stored.api_key_hash == hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    assert raw_key != stored.api_key_hash

    listed = client.get("/tenant/devices")
    assert listed.status_code == 200
    item = next(x for x in listed.json() if x["id"] == created["id"])
    assert "device_api_key" not in item
    assert "api_key_hash" not in item

    heartbeat = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": raw_key},
        json={"firmware_version": "1.4.2", "uptime_seconds": 3600},
    )
    assert heartbeat.status_code == 200, heartbeat.text
    assert heartbeat.json()["accepted"] is True
    assert heartbeat.json()["heartbeat_count"] == 1

    refreshed = client.get("/tenant/devices")
    item = next(x for x in refreshed.json() if x["id"] == created["id"])
    assert item["firmware_version"] == "1.4.2"
    assert item["heartbeat_count"] == 1
    assert item["last_seen_at"] is not None
    assert item["is_online"] is True


def test_invalid_inactive_and_unbound_device_credentials_are_rejected(client):
    created = _register_device(client, "heartbeat-sensor-002")
    invalid = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": "x" * 48},
        json={"firmware_version": "1.0.0"},
    )
    assert invalid.status_code == 401

    deactivated = client.post(f"/tenant/devices/{created['id']}/deactivate")
    assert deactivated.status_code == 200
    inactive = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": created["device_api_key"]},
        json={"firmware_version": "1.0.1"},
    )
    assert inactive.status_code == 403

    activated = client.post(f"/tenant/devices/{created['id']}/activate")
    assert activated.status_code == 200
    unbound = client.post(f"/tenant/devices/{created['id']}/unbind")
    assert unbound.status_code == 200
    assert unbound.json()["has_device_key"] is False
    stored = _platform_device(created["id"])
    assert stored.api_key_hash is None

    after_unbind = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": created["device_api_key"]},
        json={"firmware_version": "1.0.2"},
    )
    assert after_unbind.status_code == 403


def test_device_key_rotation_invalidates_old_key_and_returns_new_key_once(client):
    created = _register_device(client, "heartbeat-sensor-003")
    rotated = client.post(f"/tenant/devices/{created['id']}/rotate-key")
    assert rotated.status_code == 200, rotated.text
    new_key = rotated.json()["device_api_key"]
    assert new_key != created["device_api_key"]
    assert rotated.json()["api_key_version"] == 2
    assert "api_key_hash" not in rotated.json()

    old_key = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": created["device_api_key"]},
        json={"firmware_version": "1.0.0"},
    )
    assert old_key.status_code == 401
    new_key_response = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": new_key},
        json={"firmware_version": "1.1.0"},
    )
    assert new_key_response.status_code == 200
    listed = client.get("/tenant/devices")
    item = next(x for x in listed.json() if x["id"] == created["id"])
    assert "device_api_key" not in item
    assert item["api_key_version"] == 2


def test_unprovisioned_device_cannot_send_heartbeat(client):
    created = _register_device(client, "heartbeat-sensor-004")
    db = platform_session()
    try:
        device = db.get(PlatformDevice, created["id"])
        device.api_key_hash = None
        db.commit()
    finally:
        db.close()
    response = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": created["device_api_key"]},
        json={"firmware_version": "1.0.0"},
    )
    assert response.status_code == 401


def test_staff_cannot_register_or_rotate_device_credentials(client):
    created = _register_device(client, "heartbeat-sensor-staff-001")
    app.dependency_overrides[get_tenant_context] = lambda: TenantContext(
        user_id="staff-user", tenant_id="test-tenant", tenant_slug="test",
        tenant_role="STAFF", is_platform_super_admin=False,
    )
    denied_register = client.post("/tenant/devices", json={
        "device_uid": "heartbeat-sensor-staff-002",
        "device_type": "SENSOR", "name": "Should be denied",
    })
    assert denied_register.status_code == 403
    denied_rotate = client.post(f"/tenant/devices/{created['id']}/rotate-key")
    assert denied_rotate.status_code == 403


def test_device_key_revocation_blocks_heartbeat_and_rotation_reissues(client):
    created = _register_device(client, "heartbeat-sensor-revoke-001")
    revoked = client.post(f"/tenant/devices/{created['id']}/revoke-key")
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["has_device_key"] is False
    assert revoked.json()["key_revoked_at"] is not None

    blocked = client.post(
        f"/device-gateway/{created['device_uid']}/heartbeat",
        headers={"X-Device-Key": created["device_api_key"]},
        json={"firmware_version": "1.0.0"},
    )
    assert blocked.status_code == 401

    reissued = client.post(f"/tenant/devices/{created['id']}/rotate-key")
    assert reissued.status_code == 200
    assert reissued.json()["has_device_key"] is True
    assert reissued.json()["key_revoked_at"] is None
    assert reissued.json()["device_api_key"] != created["device_api_key"]


def test_future_heartbeat_timestamp_is_not_reported_online(client):
    created = _register_device(client, "heartbeat-sensor-future-001")
    db = platform_session()
    try:
        device = db.get(PlatformDevice, created["id"])
        device.last_seen_at = datetime.now(timezone.utc) + timedelta(days=1)
        db.commit()
    finally:
        db.close()
    listed = client.get("/tenant/devices")
    item = next(x for x in listed.json() if x["id"] == created["id"])
    assert item["is_online"] is False
