from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.tenancy import get_tenant_context


def _setup_property(client):
    organization = client.post("/organizations", json={
        "name": "Visitor Property", "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": organization["id"], "name": "Visitor Tower",
    }).json()
    room = client.post("/rooms", json={
        "building_id": building["id"], "code": "V-101",
    }).json()
    person = client.post("/persons", json={
        "name": "Host Resident", "organization_id": organization["id"],
    }).json()
    return organization, room, person


def _visitor_payload(organization, room, person, *, start=None, end=None):
    now = datetime.now(timezone.utc)
    return {
        "organization_id": organization["id"],
        "room_id": room["id"],
        "host_person_id": person["id"],
        "visitor_name": "Visitor Alice",
        "visitor_phone": "+85512345678",
        "purpose": "Family visit",
        "expected_start_at": (start or now - timedelta(minutes=30)).isoformat(),
        "expected_end_at": (end or now + timedelta(hours=2)).isoformat(),
    }


def test_visitor_pass_approval_checkin_checkout_and_immutable_timeline(client):
    organization, room, person = _setup_property(client)
    created = client.post("/visitors", json=_visitor_payload(organization, room, person))
    assert created.status_code == 201, created.text
    visitor = created.json()
    assert visitor["status"] == "PENDING"

    approved = client.post(f"/visitors/{visitor['id']}/approve", json={"note": "Host confirmed"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_by"] == "test-user"

    checked_in = client.post(f"/visitors/{visitor['id']}/check-in", json={"note": "ID checked"})
    assert checked_in.status_code == 200, checked_in.text
    assert checked_in.json()["status"] == "CHECKED_IN"
    assert checked_in.json()["checked_in_at"]

    checked_out = client.post(f"/visitors/{visitor['id']}/check-out", json={"note": "Visitor left"})
    assert checked_out.status_code == 200, checked_out.text
    assert checked_out.json()["status"] == "CHECKED_OUT"
    assert checked_out.json()["checked_out_at"]

    events = client.get(f"/visitors/{visitor['id']}/events")
    assert events.status_code == 200, events.text
    assert [row["event_type"] for row in events.json()] == [
        "CREATED", "APPROVED", "CHECKED_IN", "CHECKED_OUT",
    ]
    assert client.post(f"/visitors/{visitor['id']}/check-in", json={}).status_code == 409


def test_visitor_pass_requires_timezone_aware_timestamps(client):
    organization, room, person = _setup_property(client)
    now = datetime.now(timezone.utc)
    payload = _visitor_payload(organization, room, person)
    payload["expected_start_at"] = now.replace(tzinfo=None).isoformat()
    response = client.post("/visitors", json=payload)
    assert response.status_code == 422


def test_visitor_pass_rejects_cross_organization_room_and_invalid_time(client):
    organization, room, person = _setup_property(client)
    other = client.post("/organizations", json={
        "name": "Other Visitor Org", "org_type": "property",
    }).json()
    cross_org = _visitor_payload(other, room, person)
    assert client.post("/visitors", json=cross_org).status_code == 422

    now = datetime.now(timezone.utc)
    invalid = _visitor_payload(
        organization, room, person,
        start=now + timedelta(hours=2), end=now + timedelta(hours=1),
    )
    assert client.post("/visitors", json=invalid).status_code == 422


def test_visitor_checkin_requires_approval_and_valid_time_window(client):
    organization, room, person = _setup_property(client)
    now = datetime.now(timezone.utc)
    payload = _visitor_payload(
        organization, room, person,
        start=now + timedelta(hours=2), end=now + timedelta(hours=3),
    )
    created = client.post("/visitors", json=payload)
    assert created.status_code == 201, created.text
    visitor_id = created.json()["id"]
    assert client.post(f"/visitors/{visitor_id}/check-in", json={}).status_code == 409

    approved = client.post(f"/visitors/{visitor_id}/approve", json={})
    assert approved.status_code == 200, approved.text
    assert client.post(f"/visitors/{visitor_id}/check-in", json={}).status_code == 409


def test_staff_cannot_approve_visitor_pass(client):
    organization, room, person = _setup_property(client)
    created = client.post("/visitors", json=_visitor_payload(organization, room, person))
    assert created.status_code == 201, created.text

    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: SimpleNamespace(
        user_id="visitor-staff", tenant_id="test-tenant", tenant_slug="test",
        tenant_role="STAFF", is_platform_super_admin=False,
    )
    try:
        response = client.post(f"/visitors/{created.json()['id']}/approve", json={})
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)


def test_visitor_list_is_organization_scoped(client):
    organization, room, person = _setup_property(client)
    created = client.post("/visitors", json=_visitor_payload(organization, room, person))
    assert created.status_code == 201, created.text
    result = client.get(f"/visitors?organization_id={organization['id']}")
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 1
    assert result.json()["items"][0]["id"] == created.json()["id"]
