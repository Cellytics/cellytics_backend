from sqlalchemy import select

from database import AsyncSessionLocal
from models import Cell, User
from tests.conftest import auth_headers, login, report_payload, token_for
from tests.test_reports import last_tuesday


async def test_fellowship_codes_never_collide_across_zones(client, org):
    za = await auth_headers(client, "ZA")
    zb = await auth_headers(client, "ZB")
    codes = set()
    for headers, zone in ((za, org.zone_a), (zb, org.zone_b)):
        for i in range(3):
            r = await client.post("/api/admin/fellowships", headers=headers,
                                  json={"name": f"New {i}", "zone_id": str(zone.id)})
            assert r.status_code == 200, r.text
            codes.add(r.json()["login_code"])
    assert len(codes) == 6


async def test_zonal_admin_cannot_create_in_other_zone(client, org):
    za = await auth_headers(client, "ZA")
    r = await client.post("/api/admin/fellowships", headers=za,
                          json={"name": "Sneaky", "zone_id": str(org.zone_b.id)})
    assert r.status_code == 403


async def test_create_cell_with_leader_issues_pin_and_links_leader(client, org):
    pastor = await auth_headers(client, "FA")
    r = await client.post("/api/admin/cells", headers=pastor, json={
        "name": "Brand New", "senior_cell_id": str(org.senior_cell_a.id),
        "leader_phone": "+237699111222", "leader_name": "Grace", "meeting_time": "18:30",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    leader = body["leader"]
    assert leader["name"] == "Grace" and len(leader["initial_pin"]) == 6
    assert body["login_code"] == leader["login_code"]
    assert body["meeting_time"] == "18:30"

    async with AsyncSessionLocal() as s:
        cell = await s.get(Cell, __import__("uuid").UUID(body["id"]))
        assert str(cell.leader_id) == leader["user_id"]

    # The new leader logs in with the cell code + issued PIN and must change it
    login_r = await login(client, body["login_code"], leader["initial_pin"])
    assert login_r.status_code == 200 and login_r.json()["user"]["must_change_pin"] is True

    # Same phone again -> clean 409
    dup = await client.post("/api/admin/cells", headers=pastor, json={
        "name": "Another", "senior_cell_id": str(org.senior_cell_a.id),
        "leader_phone": "+237699111222",
    })
    assert dup.status_code == 409


async def test_duplicate_unit_name_is_409(client, org):
    pastor = await auth_headers(client, "FA")
    r = await client.post("/api/admin/cells", headers=pastor,
                          json={"name": "Cell A1", "senior_cell_id": str(org.senior_cell_a.id)})
    assert r.status_code == 409


async def test_updates_return_200_with_login_code(client, org):
    pastor = await auth_headers(client, "FA")
    r = await client.patch(f"/api/admin/cells/{org.cell_a.id}", headers=pastor,
                           json={"name": "Renamed", "default_meeting_day": "Friday"})
    assert r.status_code == 200, r.text
    assert r.json()["login_code"] == "CA1" and r.json()["default_meeting_day"] == "friday"

    r = await client.patch(f"/api/admin/senior-cells/{org.senior_cell_a.id}", headers=pastor,
                           json={"name": "Renamed SC"})
    assert r.status_code == 200 and r.json()["login_code"] == "SA"

    za = await auth_headers(client, "ZA")
    r = await client.patch(f"/api/admin/fellowships/{org.fellowship_a.id}", headers=za,
                           json={"location": "Bamenda"})
    assert r.status_code == 200 and r.json()["login_code"] == "FA"


async def test_regenerate_with_cascade_moves_logins_to_new_codes(client, org):
    za = await auth_headers(client, "ZA")
    r = await client.patch(f"/api/admin/fellowships/{org.fellowship_a.id}/regenerate-code?cascade=true",
                           headers=za)
    assert r.status_code == 200, r.text
    new_code = r.json()["login_code"]
    assert new_code != "FA"
    assert (await login(client, "FA")).status_code == 401
    assert (await login(client, new_code)).status_code == 200
    # Child cell got a new code too
    assert (await login(client, "CA1")).status_code == 401


async def test_regenerate_detaches_copied_user_codes(client, org):
    # Older data copied the unit code onto the leader's user row
    async with AsyncSessionLocal() as s:
        user = await s.get(User, org.cell_leader_a.id)
        user.login_code = "CA1"
        await s.commit()
    pastor = await auth_headers(client, "FA")
    r = await client.patch(f"/api/admin/cells/{org.cell_a.id}/regenerate-code", headers=pastor)
    new_code = r.json()["login_code"]
    assert (await login(client, "CA1")).status_code == 401
    assert (await login(client, new_code)).json()["user"]["id"] == str(org.cell_leader_a.id)


async def test_delete_cell_with_reports_deactivates(client, org):
    leader = await auth_headers(client, "CA1")
    await client.post("/api/reports/submit", headers=leader,
                      json=report_payload(org.cell_a.id, last_tuesday()))
    pastor = await auth_headers(client, "FA")
    r = await client.delete(f"/api/admin/cells/{org.cell_a.id}", headers=pastor)
    assert r.status_code == 200 and r.json()["deactivated"] is True
    # Report history kept
    assert (await client.get("/api/reports", headers=pastor)).json()["count"] == 1
    # Empty cell is really deleted
    r = await client.delete(f"/api/admin/cells/{org.cell2_a.id}", headers=pastor)
    assert r.json()["deactivated"] is False


async def test_cannot_delete_units_with_children(client, org):
    za = await auth_headers(client, "ZA")
    assert (await client.delete(f"/api/admin/fellowships/{org.fellowship_a.id}",
                                headers=za)).status_code == 409
    sa = await token_for(org.system_admin)
    assert (await client.delete(f"/api/admin/zones/{org.zone_a.id}", headers=sa)).status_code == 409


async def test_create_user_permissions(client, org):
    pastor = await auth_headers(client, "FA")
    ok = await client.post("/api/admin/users", headers=pastor, json={
        "phone": "+237677000555", "name": "New Leader", "role": "cell_leader",
        "cell_id": str(org.cell2_a.id),
    })
    assert ok.status_code == 200, ok.text
    assert ok.json()["initial_pin"] != "123456" and ok.json()["login_code"] == "CA2"

    # Can't create in another fellowship, or create a peer
    assert (await client.post("/api/admin/users", headers=pastor, json={
        "phone": "+237677000556", "name": "X", "role": "cell_leader",
        "cell_id": str(org.cell2_b.id)})).status_code == 403
    assert (await client.post("/api/admin/users", headers=pastor, json={
        "phone": "+237677000557", "name": "X", "role": "fellowship_pastor",
        "fellowship_id": str(org.fellowship_a.id)})).status_code == 403


async def test_list_users_scoping(client, org):
    pastor = await auth_headers(client, "FA")
    users = (await client.get("/api/admin/users", headers=pastor)).json()
    assert {u["role"] for u in users} == {"fellowship_pastor", "senior_cell_leader", "cell_leader"}
    assert all("pin" not in key for u in users for key in u if key != "must_change_pin")
    leader = await auth_headers(client, "CA1")
    assert (await client.get("/api/admin/users", headers=leader)).status_code == 403


async def test_list_cells_by_fellowship_and_scope(client, org):
    za = await auth_headers(client, "ZA")
    r = await client.get(f"/api/admin/cells?fellowship_id={org.fellowship_a.id}", headers=za)
    assert r.status_code == 200
    assert {c["name"] for c in r.json()} == {"Cell A1", "Cell A2"}
    assert all(c["login_code"] for c in r.json())
    # Another zone's fellowship is off limits
    assert (await client.get(f"/api/admin/cells?fellowship_id={org.fellowship_b.id}",
                             headers=za)).status_code == 403


async def test_senior_cell_stats_include_code_and_leader(client, org):
    pastor = await auth_headers(client, "FA")
    r = await client.get(f"/api/dashboards/fellowship/{org.fellowship_a.id}/senior-cells", headers=pastor)
    assert r.status_code == 200, r.text
    sc = r.json()["senior_cells"][0]
    assert sc["login_code"] == "SA" and sc["leader_name"] == org.senior_leader_a.name
