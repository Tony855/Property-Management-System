def _setup_room_and_person(client):
    org = client.post("/organizations", json={"name": "门禁测试物业", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "C栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "101"}).json()
    person = client.post("/persons", json={"name": "门禁租户", "organization_id": org["id"]}).json()
    return room, person


def _device_headers():
    return {"X-Access-Device-Key": "test-device-secret-" + "x" * 40}


def test_access_granted_and_denied(client, monkeypatch):
    monkeypatch.setenv("EPMS_ACCESS_DEVICE_API_KEY", _device_headers()["X-Access-Device-Key"])
    room, person = _setup_room_and_person(client)

    response = client.post("/access/credentials", json={
        "person_id": person["id"], "room_id": room["id"], "credential_code": "CARD-001",
    })
    assert response.status_code == 201, response.text
    cred = response.json()
    assert cred["status"] == "active"
    assert cred["credential_code"] == "CARD-001"

    # The plaintext code is returned only by issuance, never by list/read APIs.
    listed = client.get("/access/credentials")
    assert listed.status_code == 200, listed.text
    assert len(listed.json()) == 1
    assert "credential_code" not in listed.json()[0]
    assert "credential_hash" not in listed.json()[0]
    assert "CARD-001" not in listed.text

    ok_response = client.post("/access/attempt", json={
        "credential_code": "CARD-001", "room_id": room["id"],
    }, headers=_device_headers())
    assert ok_response.status_code == 200, ok_response.text
    assert ok_response.json()["action"] == "granted"

    # 撤销权限后应被拒绝
    revoked = client.post(f"/access/credentials/{cred['id']}/revoke")
    assert revoked.status_code == 200, revoked.text
    denied_response = client.post("/access/attempt", json={
        "credential_code": "CARD-001", "room_id": room["id"],
    }, headers=_device_headers())
    assert denied_response.status_code == 200, denied_response.text
    assert denied_response.json()["action"] == "denied"

    # 不存在的凭证
    unknown_response = client.post("/access/attempt", json={
        "credential_code": "NOT-EXIST", "room_id": room["id"],
    }, headers=_device_headers())
    assert unknown_response.status_code == 200, unknown_response.text
    assert unknown_response.json()["action"] == "denied"


def test_access_logs_query(client, monkeypatch):
    monkeypatch.setenv("EPMS_ACCESS_DEVICE_API_KEY", _device_headers()["X-Access-Device-Key"])
    room, person = _setup_room_and_person(client)
    credential = client.post("/access/credentials", json={
        "person_id": person["id"], "room_id": room["id"], "credential_code": "CARD-002",
    })
    assert credential.status_code == 201, credential.text
    for _ in range(3):
        response = client.post("/access/attempt", json={
            "credential_code": "CARD-002", "room_id": room["id"],
        }, headers=_device_headers())
        assert response.status_code == 200, response.text

    logs = client.get(f"/access/logs?room_id={room['id']}").json()
    assert len(logs) == 3
    assert all(log["action"] == "granted" for log in logs)
