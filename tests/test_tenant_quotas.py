from app.platform_models import PlatformSubscription, SubscriptionPlan
from app.tenancy import platform_session


def set_test_plan_limits(*, buildings=10000, units=10000):
    db = platform_session()
    try:
        subscription = db.query(PlatformSubscription).filter_by(tenant_id="test-tenant").one()
        plan = db.get(SubscriptionPlan, subscription.plan_id)
        plan.max_buildings = buildings
        plan.max_units = units
        db.commit()
    finally:
        db.close()


def test_building_quota_blocks_creation_at_plan_limit(client):
    from app import models
    from app.database import SessionLocal

    org = client.post("/organizations", json={"name": "Quota Test", "org_type": "property"}).json()
    set_test_plan_limits(buildings=1)
    first = client.post("/buildings", json={"organization_id": org["id"], "name": "B1"})
    assert first.status_code == 200
    second = client.post("/buildings", json={"organization_id": org["id"], "name": "B2"})
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "PLAN_QUOTA_EXCEEDED"


def test_unit_quota_blocks_room_creation_at_plan_limit(client):
    org = client.post("/organizations", json={"name": "Unit Quota Test", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "B1"}).json()
    set_test_plan_limits(units=1)
    first = client.post("/rooms", json={"building_id": building["id"], "code": "101"})
    assert first.status_code == 200
    second = client.post("/rooms", json={"building_id": building["id"], "code": "102"})
    assert second.status_code == 409
    assert second.json()["detail"]["resource"] == "units"
