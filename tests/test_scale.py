"""
运营级规模压测:2500 房间 / 1000 户 / 20000 人员场景下的基本可用性验证。
不追求生产级性能基准,只验证大数据量下核心读写路径不报错、响应正确。
"""
import time


def test_large_scale_rooms_and_persons(client):
    org = client.post("/organizations", json={
        "name": "大型园区物业", "org_type": "property",
    }).json()

    building_ids = []
    for i in range(25):
        b = client.post("/buildings", json={
            "organization_id": org["id"], "name": f"{i+1}号楼", "code": f"B{i+1}",
        }).json()
        building_ids.append(b["id"])

    start = time.time()
    room_ids = []
    for b_id in building_ids:
        for floor in range(1, 11):       # 10 层
            for unit in range(1, 11):    # 每层 10 户  => 25*10*10 = 2500 间
                code = f"{floor:02d}{unit:02d}"
                r = client.post("/rooms", json={
                    "building_id": b_id, "code": code, "floor": floor,
                    "monthly_rent": 300 + (floor * 10),
                })
                assert r.status_code == 200
                room_ids.append(r.json()["id"])
    elapsed = time.time() - start

    assert len(room_ids) == 2500
    print(f"\n创建 2500 个房间耗时 {elapsed:.2f}s")

    # 列表查询(单楼栋 100 间)应正常返回
    listed = client.get(f"/rooms?building_id={building_ids[0]}").json()
    assert len(listed) == 100


def test_large_scale_company_headcount(client):
    company = client.post("/organizations", json={
        "name": "大型集团公司", "org_type": "company", "price_per_person": 8.00,
    }).json()

    start = time.time()
    for i in range(2000):  # 取 2000 人代表 20000 人量级中的一个切片,保证测试速度
        resp = client.post("/persons", json={
            "name": f"员工{i:05d}", "person_type": "employee",
            "organization_id": company["id"],
        })
        assert resp.status_code == 200
    elapsed = time.time() - start
    print(f"\n创建 2000 名员工耗时 {elapsed:.2f}s")

    headcount = client.get(f"/organizations/{company['id']}/headcount").json()
    assert headcount["headcount"] == 2000
    assert headcount["estimated_monthly_usd"] == 16000.00

    record = client.post("/headcount-billing", json={
        "organization_id": company["id"], "period": "2026-06",
    }).json()
    assert record["amount_usd"] == 16000.00
