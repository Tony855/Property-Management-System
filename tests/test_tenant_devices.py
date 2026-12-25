from app.platform_models import PlatformDevice, PlatformSubscription, SubscriptionPlan
from app.tenancy import platform_session


def set_device_limit(limit):
    db = platform_session()
    try:
        subscription = db.query(PlatformSubscription).filter_by(tenant_id="test-tenant").one()
        plan = db.get(SubscriptionPlan, subscription.plan_id)
        plan.max_devices = limit
        db.commit()
    finally:
        db.close()


def test_device_quota_deactivation_and_reactivation(client):
    set_device_limit(1)
    first = client.post("/tenant/devices", json={
        "device_uid": "meter-0001", "device_type": "WATER_METER", "name": "Water meter 1"
    })
    assert first.status_code == 201
    first_id = first.json()["id"]

    blocked = client.post("/tenant/devices", json={
        "device_uid": "meter-0002", "device_type": "WATER_METER", "name": "Water meter 2"
    })
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "PLAN_QUOTA_EXCEEDED"
    assert blocked.json()["detail"]["resource"] == "devices"

    deactivated = client.post(f"/tenant/devices/{first_id}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "INACTIVE"

    second = client.post("/tenant/devices", json={
        "device_uid": "meter-0002", "device_type": "WATER_METER", "name": "Water meter 2"
    })
    assert second.status_code == 201

    reactivation = client.post(f"/tenant/devices/{first_id}/activate")
    assert reactivation.status_code == 409
    assert reactivation.json()["detail"]["code"] == "PLAN_QUOTA_EXCEEDED"


def test_device_uid_is_normalized_and_globally_unique(client):
    first = client.post("/tenant/devices", json={
        "device_uid": "  sensor-unique-01 ", "device_type": "SENSOR", "name": "Sensor"
    })
    assert first.status_code == 201
    assert first.json()["device_uid"] == "SENSOR-UNIQUE-01"

    duplicate = client.post("/tenant/devices", json={
        "device_uid": "sensor-unique-01", "device_type": "SENSOR", "name": "Duplicate"
    })
    assert duplicate.status_code == 409


def test_unbound_device_cannot_be_reactivated(client):
    created = client.post("/tenant/devices", json={
        "device_uid": "lock-0001", "device_type": "ACCESS_CONTROLLER", "name": "Door controller"
    })
    assert created.status_code == 201
    device_id = created.json()["id"]

    unbound = client.post(f"/tenant/devices/{device_id}/unbind")
    assert unbound.status_code == 200
    assert unbound.json()["status"] == "UNBOUND"

    activated = client.post(f"/tenant/devices/{device_id}/activate")
    assert activated.status_code == 409


def test_device_list_is_tenant_scoped(client):
    created = client.post("/tenant/devices", json={
        "device_uid": "tenant-scope-001", "device_type": "SENSOR", "name": "Tenant device"
    })
    assert created.status_code == 201
    listed = client.get("/tenant/devices")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [created.json()["id"]]
