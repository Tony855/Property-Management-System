def _setup_room_and_person(client):
    org = client.post("/organizations", json={"name": "门禁测试物业", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "C栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "101"}).json()
    person = client.post("/persons", json={"name": "门禁租户"}).json()
    return room, person


def test_access_granted_and_denied(client):
    room, person = _setup_room_and_person(client)

    cred = client.post("/access/credentials", json={
        "person_id": person["id"], "room_id": room["id"], "credential_code": "CARD-001",
    }).json()
    assert cred["status"] == "active"

    ok_log = client.post("/access/attempt", json={
        "credential_code": "CARD-001", "room_id": room["id"],
    }).json()
    assert ok_log["action"] == "granted"

    # 撤销权限后应被拒绝
    client.post(f"/access/credentials/{cred['id']}/revoke")
    denied_log = client.post("/access/attempt", json={
        "credential_code": "CARD-001", "room_id": room["id"],
    }).json()
    assert denied_log["action"] == "denied"

    # 不存在的凭证
    unknown_log = client.post("/access/attempt", json={
        "credential_code": "NOT-EXIST", "room_id": room["id"],
    }).json()
    assert unknown_log["action"] == "denied"


def test_access_logs_query(client):
    room, person = _setup_room_and_person(client)
    client.post("/access/credentials", json={
        "person_id": person["id"], "room_id": room["id"], "credential_code": "CARD-002",
    })
    for _ in range(3):
        client.post("/access/attempt", json={"credential_code": "CARD-002", "room_id": room["id"]})

    logs = client.get(f"/access/logs?room_id={room['id']}").json()
    assert len(logs) == 3
    assert all(l["action"] == "granted" for l in logs)
