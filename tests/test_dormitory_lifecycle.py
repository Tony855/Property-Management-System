import uuid

from app.tenancy import TenantContext, get_tenant_context, get_tenant_db


def _create_org(client, name, org_type):
    response = client.post("/organizations", json={"name": name, "org_type": org_type})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _setup_dormitory(client, employee_count=1, bed_count=1, link=True):
    suffix = uuid.uuid4().hex[:8]
    company_id = _create_org(client, f"Company {suffix}", "company")
    dormitory_id = _create_org(client, f"Dormitory {suffix}", "dormitory")
    building = client.post("/buildings", json={
        "organization_id": dormitory_id, "name": f"Building {suffix}", "code": suffix,
    })
    assert building.status_code == 200, building.text
    room = client.post("/rooms", json={
        "building_id": building.json()["id"], "code": f"R-{suffix}", "floor": 1,
    })
    assert room.status_code == 200, room.text

    department = client.post("/dormitory/departments", json={
        "organization_id": company_id, "code": f"HR-{suffix}", "name": "Human Resources",
    })
    assert department.status_code == 201, department.text

    employees = []
    for index in range(employee_count):
        person = client.post("/persons", json={
            "name": f"Employee {index} {suffix}", "person_type": "employee",
            "organization_id": company_id, "phone": f"+855{suffix}{index}",
        })
        assert person.status_code == 200, person.text
        profile = client.post("/dormitory/employees", json={
            "person_id": person.json()["id"], "organization_id": company_id,
            "department_id": department.json()["id"],
            "employee_no": f"EMP-{suffix}-{index}", "hired_on": "2026-01-01",
        })
        assert profile.status_code == 201, profile.text
        employees.append({"person": person.json(), "profile": profile.json()})

    if link:
        linked = client.post("/dormitory/organization-links", json={
            "company_organization_id": company_id,
            "dormitory_organization_id": dormitory_id,
        })
        assert linked.status_code == 201, linked.text

    beds = []
    for index in range(bed_count):
        response = client.post("/dormitory/beds", json={
            "room_id": room.json()["id"], "bed_code": f"BED-{index + 1}",
        })
        assert response.status_code == 201, response.text
        beds.append(response.json())

    return {
        "company_id": company_id, "dormitory_id": dormitory_id,
        "building_id": building.json()["id"], "room_id": room.json()["id"],
        "employees": employees, "beds": beds,
    }


def _request_stay(client, employee, dormitory_id, start="2026-12-01"):
    response = client.post("/dormitory/stay-requests", json={
        "employee_profile_id": employee["profile"]["id"],
        "dormitory_organization_id": dormitory_id,
        "requested_start_date": start,
        "request_reason": "企业员工住宿申请",
    })
    assert response.status_code == 201, response.text
    return response.json()


def _approve(client, request_id, bed_id):
    return client.post(f"/dormitory/stay-requests/{request_id}/approve", json={
        "bed_id": bed_id, "reason": "核验员工身份与宿舍资格",
    })


def test_one_bed_cannot_be_assigned_to_two_employees(client):
    data = _setup_dormitory(client, employee_count=2, bed_count=1)
    first = _request_stay(client, data["employees"][0], data["dormitory_id"])
    second = _request_stay(client, data["employees"][1], data["dormitory_id"])

    approved = _approve(client, first["id"], data["beds"][0]["id"])
    assert approved.status_code == 201, approved.text
    blocked = _approve(client, second["id"], data["beds"][0]["id"])
    assert blocked.status_code == 409

    beds = client.get("/dormitory/beds", params={
        "dormitory_organization_id": data["dormitory_id"],
    })
    assert beds.status_code == 200
    assert beds.json()[0]["occupied"] is True


def test_transfer_and_checkout_keep_assignment_history(client):
    data = _setup_dormitory(client, employee_count=1, bed_count=2)
    request = _request_stay(client, data["employees"][0], data["dormitory_id"])
    assigned = _approve(client, request["id"], data["beds"][0]["id"])
    assert assigned.status_code == 201, assigned.text

    moved = client.post(f"/dormitory/assignments/{assigned.json()['id']}/move", json={
        "new_bed_id": data["beds"][1]["id"],
        "effective_date": "2026-12-02",
        "reason": "因宿舍调整更换床位",
    })
    assert moved.status_code == 200, moved.text
    assert moved.json()["ended_assignment"]["status"] == "ENDED"
    assert moved.json()["ended_assignment"]["end_date"] == "2026-12-01"
    assert moved.json()["new_assignment"]["status"] == "ACTIVE"

    checked_out = client.post(
        f"/dormitory/assignments/{moved.json()['new_assignment']['id']}/checkout",
        json={"end_date": "2026-12-20", "reason": "员工办理退宿"},
    )
    assert checked_out.status_code == 200, checked_out.text
    assert checked_out.json()["status"] == "ENDED"

    events = client.get(f"/dormitory/employees/{data['employees'][0]['profile']['id']}/events")
    assert events.status_code == 200
    actions = {row["action"] for row in events.json()}
    assert {"REQUEST_CREATED", "BED_ASSIGNED", "BED_TRANSFERRED_OUT", "BED_TRANSFERRED_IN", "BED_CHECKED_OUT"} <= actions


def test_employee_offboarding_ends_stay_and_revokes_access_credential(client):
    data = _setup_dormitory(client, employee_count=1, bed_count=1)
    employee = data["employees"][0]
    request = _request_stay(client, employee, data["dormitory_id"])
    assigned = _approve(client, request["id"], data["beds"][0]["id"])
    assert assigned.status_code == 201, assigned.text

    credential = client.post("/access/credentials", json={
        "person_id": employee["person"]["id"],
        "room_id": data["room_id"],
        "credential_code": f"OFFBOARD-{uuid.uuid4().hex}",
    })
    assert credential.status_code == 201, credential.text
    bypass = client.delete(f"/persons/{employee['person']['id']}")
    assert bypass.status_code == 409

    result = client.post(
        f"/dormitory/employees/{employee['profile']['id']}/offboard",
        json={"left_on": "2026-12-15", "reason": "员工劳动关系终止"},
    )
    assert result.status_code == 200, result.text
    assert result.json()["employment_status"] == "LEFT"
    assert result.json()["ended_assignment_id"] == assigned.json()["id"]
    assert result.json()["access_credentials_revoked"] == 1
    credentials = client.get("/access/credentials", params={"person_id": employee["person"]["id"]})
    assert credentials.status_code == 200
    assert credentials.json()[0]["status"] == "revoked"

    events = client.get(f"/dormitory/employees/{employee['profile']['id']}/events")
    assert events.status_code == 200
    assert any(row["action"] == "EMPLOYEE_OFFBOARDED" for row in events.json())



def test_stay_request_requires_explicit_company_dormitory_link(client):
    data = _setup_dormitory(client, employee_count=1, bed_count=1, link=False)
    response = client.post("/dormitory/stay-requests", json={
        "employee_profile_id": data["employees"][0]["profile"]["id"],
        "dormitory_organization_id": data["dormitory_id"],
        "requested_start_date": "2026-12-01",
        "request_reason": "企业员工住宿申请",
    })
    assert response.status_code == 409
    assert "宿舍资源" in response.json()["detail"]


def test_stay_request_and_assignment_reads_do_not_leak_ungranted_company_people(client):
    data = _setup_dormitory(client, employee_count=1, bed_count=1)
    request = _request_stay(client, data["employees"][0], data["dormitory_id"])
    approved = _approve(client, request["id"], data["beds"][0]["id"])
    assert approved.status_code == 201, approved.text

    from app.main import app
    from app.access_control import OrganizationAccessGrant

    tenant_db_generator = app.dependency_overrides[get_tenant_db]()
    tenant_db = next(tenant_db_generator)
    try:
        tenant_db.add(OrganizationAccessGrant(
            id=uuid.uuid4().hex, user_id="restricted-user",
            organization_id=data["dormitory_id"], can_read=True, can_write=False,
            created_by="test-user",
        ))
        tenant_db.commit()
    finally:
        tenant_db_generator.close()

    app.dependency_overrides[get_tenant_context] = lambda: TenantContext(
        user_id="restricted-user", tenant_id="test-tenant", tenant_slug="test",
        tenant_role="STAFF", is_platform_super_admin=False,
    )
    try:
        requests = client.get("/dormitory/stay-requests", params={
            "dormitory_organization_id": data["dormitory_id"],
        })
        assignments = client.get("/dormitory/assignments", params={
            "dormitory_organization_id": data["dormitory_id"],
        })
        assert requests.status_code == 200
        assert requests.json() == []
        assert assignments.status_code == 200
        assert assignments.json() == []
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)
        tenant_db_generator = app.dependency_overrides[get_tenant_db]()
        tenant_db = next(tenant_db_generator)
        try:
            tenant_db.query(OrganizationAccessGrant).filter_by(
                user_id="restricted-user", organization_id=data["dormitory_id"]
            ).delete(synchronize_session=False)
            tenant_db.commit()
        finally:
            tenant_db_generator.close()


def test_atomic_employee_onboarding_rolls_back_orphan_person_on_conflict(client):
    suffix = uuid.uuid4().hex[:8]
    company_id = _create_org(client, f"Onboarding Company {suffix}", "company")
    department = client.post("/dormitory/departments", json={
        "organization_id": company_id, "code": f"ONB-{suffix}", "name": "People Operations",
    })
    assert department.status_code == 201, department.text

    payload = {
        "name": f"New Employee {suffix}", "phone": f"+855{suffix}",
        "organization_id": company_id, "department_id": department.json()["id"],
        "employee_no": f"ONB-{suffix}", "hired_on": "2026-12-01",
    }
    created = client.post("/dormitory/employees/onboard", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["employment_status"] == "ACTIVE"

    duplicate = client.post("/dormitory/employees/onboard", json={
        **payload, "name": f"Orphan Candidate {suffix}", "phone": f"+856{suffix}",
    })
    assert duplicate.status_code == 409

    employees = client.get("/dormitory/employees", params={"organization_id": company_id})
    people = client.get("/persons", params={"organization_id": company_id})
    assert employees.status_code == 200
    assert people.status_code == 200
    assert len(employees.json()) == 1
    assert len(people.json()) == 1
