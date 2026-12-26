from types import SimpleNamespace

from app.tenancy import get_tenant_context


def _limited_staff():
    return SimpleNamespace(
        user_id="limited-access-user",
        tenant_id="test-tenant",
        tenant_slug="test",
        tenant_role="STAFF",
        is_platform_super_admin=False,
    )


def _property_fixture(client):
    organization = client.post("/organizations", json={
        "name": "Access scope", "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": organization["id"], "name": "Access building",
    }).json()
    room = client.post("/rooms", json={
        "building_id": building["id"], "code": "AC-101",
    }).json()
    person = client.post("/persons", json={
        "name": "Access resident", "organization_id": organization["id"],
    }).json()
    return organization, building, room, person


def test_access_credentials_and_logs_are_organization_scoped(client):
    _, _, room, person = _property_fixture(client)
    credential = client.post("/access/credentials", json={
        "person_id": person["id"], "room_id": room["id"],
        "credential_code": "ACCESS-TEST-0001",
    })
    assert credential.status_code == 201, credential.text
    credential_id = credential.json()["id"]

    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: _limited_staff()
    try:
        assert client.get("/access/credentials").json() == []
        assert client.get(f"/access/credentials?room_id={room['id']}").status_code == 404
        assert client.get(f"/access/credentials?person_id={person['id']}").status_code == 404
        assert client.post(f"/access/credentials/{credential_id}/revoke").status_code == 404
        assert client.get("/access/logs").json() == []
        assert client.get(f"/access/logs?room_id={room['id']}").status_code == 404
        assert client.get(f"/access/logs?person_id={person['id']}").status_code == 404
        assert client.post("/access/credentials", json={
            "person_id": person["id"], "room_id": room["id"],
            "credential_code": "ACCESS-TEST-0002",
        }).status_code == 404
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)


def test_access_credential_rejects_cross_organization_person_room(client):
    _, _, first_room, _ = _property_fixture(client)
    second_org = client.post("/organizations", json={
        "name": "Other organization", "org_type": "property",
    }).json()
    second_person = client.post("/persons", json={
        "name": "Other resident", "organization_id": second_org["id"],
    }).json()
    response = client.post("/access/credentials", json={
        "person_id": second_person["id"], "room_id": first_room["id"],
        "credential_code": "ACCESS-CROSS-ORG",
    })
    assert response.status_code == 422


def test_access_attempt_requires_configured_device_secret(client, monkeypatch):
    _, _, room, _ = _property_fixture(client)
    monkeypatch.delenv("EPMS_ACCESS_DEVICE_API_KEY", raising=False)
    payload = {"credential_code": "UNKNOWN", "room_id": room["id"]}
    assert client.post("/access/attempt", json=payload).status_code == 503
    monkeypatch.setenv("EPMS_ACCESS_DEVICE_API_KEY", "a" * 40)
    assert client.post("/access/attempt", json=payload).status_code == 401
    response = client.post("/access/attempt", json=payload, headers={
        "X-Access-Device-Key": "a" * 40,
    })
    assert response.status_code == 200
    assert response.json()["action"] == "denied"


def test_access_credential_code_is_unique_and_validity_is_ordered(client):
    _, _, room, person = _property_fixture(client)
    payload = {
        "person_id": person["id"], "room_id": room["id"],
        "credential_code": "ACCESS-UNIQUE-0001",
    }
    assert client.post("/access/credentials", json=payload).status_code == 201
    duplicate = client.post("/access/credentials", json=payload)
    assert duplicate.status_code == 409
    invalid_period = client.post("/access/credentials", json={
        **payload, "credential_code": "ACCESS-INVALID-DATE",
        "valid_from": "2026-12-26", "valid_to": "2026-12-25",
    })
    assert invalid_period.status_code == 422
