import uuid

from app.platform_models import PlatformMembership
from app.tenancy import TenantContext, get_tenant_context, platform_session
from app.main import app


def create_work_order_fixture(client):
    org = client.post("/organizations", json={"name": "Repair Org", "org_type": "property"})
    assert org.status_code == 200, org.text
    organization_id = org.json()["id"]
    building = client.post("/buildings", json={"organization_id": organization_id, "name": "Tower"})
    assert building.status_code == 200, building.text
    room = client.post("/rooms", json={"building_id": building.json()["id"], "code": "R-101"})
    assert room.status_code == 200, room.text
    work_order = client.post("/maintenance/work-orders", json={
        "organization_id": organization_id, "room_id": room.json()["id"],
        "title": "Water pipe leak", "description": "Water is leaking under the kitchen sink.",
        "category": "PLUMBING", "priority": "HIGH",
    })
    assert work_order.status_code == 201, work_order.text
    return organization_id, room.json()["id"], work_order.json()


def add_staff_membership(client, organization_id):
    platform_db = platform_session()
    try:
        platform_db.add(PlatformMembership(
            id=uuid.uuid4().hex, user_id="test-user", tenant_id="test-tenant",
            role="STAFF", is_active=True,
        ))
        platform_db.commit()
    finally:
        platform_db.close()
    grant = client.post(f"/organizations/{organization_id}/access-grants", json={
        "user_id": "test-user", "can_read": True, "can_write": False,
    })
    assert grant.status_code == 200, grant.text


def test_create_list_and_immutable_work_order_events(client):
    organization_id, room_id, created = create_work_order_fixture(client)
    assert created["status"] == "SUBMITTED"
    listed = client.get("/maintenance/work-orders", params={"organization_id": organization_id})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["room_id"] == room_id
    events = client.get(f"/maintenance/work-orders/{created['id']}/events")
    assert events.status_code == 200
    assert [x["event_type"] for x in events.json()] == ["CREATED"]
    assert events.json()[0]["new_status"] == "SUBMITTED"


def test_assigned_staff_can_progress_and_comment_but_cannot_reject(client):
    organization_id, _, created = create_work_order_fixture(client)
    accepted = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "ACCEPTED", "note": "Manager accepted the repair request",
    })
    assert accepted.status_code == 200, accepted.text
    add_staff_membership(client, organization_id)
    assigned = client.post(f"/maintenance/work-orders/{created['id']}/assign", json={
        "assigned_user_id": "test-user", "note": "Assigned to on-duty technician",
    })
    assert assigned.status_code == 200, assigned.text
    app.dependency_overrides[get_tenant_context] = lambda: TenantContext(
        user_id="test-user", tenant_id="test-tenant", tenant_slug="test-tenant",
        tenant_role="STAFF", is_platform_super_admin=False,
    )
    started = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "IN_PROGRESS", "note": "Technician started repair",
    })
    assert started.status_code == 200, started.text
    comment = client.post(f"/maintenance/work-orders/{created['id']}/comments", json={"note": "Replacement part ordered"})
    assert comment.status_code == 201, comment.text
    denied = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "CANCELLED", "note": "Technician cannot cancel",
    })
    assert denied.status_code == 403
    waiting = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "WAITING_PARTS", "note": "Waiting for replacement part",
    })
    assert waiting.status_code == 200, waiting.text
    resumed = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "IN_PROGRESS", "note": "Part arrived",
    })
    assert resumed.status_code == 200, resumed.text
    completed = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "COMPLETED", "note": "Repair tested and completed",
    })
    assert completed.status_code == 200, completed.text
    assert completed.json()["completed_at"] is not None
    reopen = client.post(f"/maintenance/work-orders/{created['id']}/status", json={
        "status": "IN_PROGRESS", "note": "Cannot reopen terminal work order",
    })
    assert reopen.status_code == 409


def test_work_order_assignment_requires_active_non_viewer_member(client):
    _, _, created = create_work_order_fixture(client)
    invalid = client.post(f"/maintenance/work-orders/{created['id']}/assign", json={
        "assigned_user_id": "missing-user", "note": "Invalid assignment",
    })
    assert invalid.status_code == 422

    platform_db = platform_session()
    try:
        platform_db.add(PlatformMembership(
            id=uuid.uuid4().hex, user_id="test-user", tenant_id="test-tenant",
            role="VIEWER", is_active=True,
        ))
        platform_db.commit()
    finally:
        platform_db.close()
    viewer = client.post(f"/maintenance/work-orders/{created['id']}/assign", json={
        "assigned_user_id": "test-user", "note": "Viewer cannot execute repairs",
    })
    assert viewer.status_code == 422


def test_work_order_rejects_room_from_different_organization(client):
    org1 = client.post("/organizations", json={"name": "Repair Org 1", "org_type": "property"}).json()
    org2 = client.post("/organizations", json={"name": "Repair Org 2", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org2["id"], "name": "Other Tower"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "X-101"}).json()
    result = client.post("/maintenance/work-orders", json={
        "organization_id": org1["id"], "room_id": room["id"],
        "title": "Cross organization attempt", "description": "Must be rejected.",
    })
    assert result.status_code == 422


def test_assignment_requires_target_organization_access(client):
    organization_id, _, created = create_work_order_fixture(client)
    platform_db = platform_session()
    try:
        platform_db.add(PlatformMembership(
            id=uuid.uuid4().hex, user_id="test-user", tenant_id="test-tenant",
            role="STAFF", is_active=True,
        ))
        platform_db.commit()
    finally:
        platform_db.close()

    denied = client.post(f"/maintenance/work-orders/{created['id']}/assign", json={
        "assigned_user_id": "test-user", "note": "No organization access yet",
    })
    assert denied.status_code == 422
    assert "组织的读取权限" in denied.json()["detail"]

    grant = client.post(f"/organizations/{organization_id}/access-grants", json={
        "user_id": "test-user", "can_read": True, "can_write": False,
    })
    assert grant.status_code == 200, grant.text
    allowed = client.post(f"/maintenance/work-orders/{created['id']}/assign", json={
        "assigned_user_id": "test-user", "note": "Organization access granted",
    })
    assert allowed.status_code == 200, allowed.text
