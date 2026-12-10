"""The super admin's system overview and account unlocking."""

from datetime import timedelta
from uuid import UUID

from database import AsyncSessionLocal
from models import CellReport, User
from tests.conftest import auth_headers, report_payload, token_for
from utils.helpers import local_today, utcnow


async def test_only_the_super_admin_sees_the_system(client, org):
    r = await client.get("/api/admin/system", headers=await auth_headers(client, "ZA"))
    assert r.status_code == 403
    r = await client.get("/api/admin/system", headers=await token_for(org.system_admin))
    assert r.status_code == 200, r.text


async def test_system_overview_covers_every_zone(client, org):
    # Cell A1 reports this week; cell B1's leader gets locked out.
    leader = await auth_headers(client, "CA1")
    r = await client.post("/api/reports/submit", headers=leader,
                          json=report_payload(org.cell_a.id, meeting_date=local_today().isoformat()))
    assert r.status_code in (200, 201), r.text
    report_id = r.json()["id"]
    async with AsyncSessionLocal() as s:
        report = await s.get(CellReport, UUID(report_id))
        report.submitted_at = utcnow() - timedelta(days=5)  # waiting on the pastor
        locked = await s.get(User, org.cell_leader_b.id)
        locked.locked_until = utcnow() + timedelta(minutes=10)
        await s.commit()

    data = (await client.get("/api/admin/system", headers=await token_for(org.system_admin))).json()

    assert data["counts"] == {"zones": 2, "fellowships": 2, "senior_cells": 2, "cells": 4, "users": 9}
    assert data["health"]["storage"] == "Database"
    assert data["health"]["database_ms"] >= 0

    pulse = {p["fellowship"]: p for p in data["pulse"]}
    assert pulse["Fellowship A"]["cells"] == 2 and pulse["Fellowship A"]["reported"] == 1
    assert pulse["Fellowship A"]["awaiting_review"] == 1
    assert pulse["Fellowship B"]["reported"] == 0
    assert data["pulse_totals"]["reported"] == 1

    cell_leaders = next(a for a in data["adoption"] if a["role"] == "cell_leader")
    assert cell_leaders["total"] == 2 and cell_leaders["signed_in"] == 1 and cell_leaders["locked"] == 1

    attention = data["attention"]
    assert [u["name"] for u in attention["locked"]] == [org.cell_leader_b.name]
    assert {u["unit"] for u in attention["never_signed_in"]} >= {"Cell B1"}
    assert all(u["role"] != "system_admin" for u in attention["never_signed_in"])
    assert {(u["type"], u["name"]) for u in attention["units_without_leader"]} == {("cell", "Cell A2"), ("cell", "Cell B2")}
    assert [o["id"] for o in attention["overdue_reviews"]] == [report_id]

    kinds = {e["type"] for e in data["activity"]}
    assert {"sign_in", "report"} <= kinds


async def test_unlock_follows_who_may_manage_whom(client, org):
    async with AsyncSessionLocal() as s:
        user = await s.get(User, org.cell_leader_a.id)
        user.failed_login_attempts = 5
        user.locked_until = utcnow() + timedelta(minutes=10)
        await s.commit()

    other_zone = await auth_headers(client, "ZB")
    r = await client.post(f"/api/admin/users/{org.cell_leader_a.id}/unlock", headers=other_zone)
    assert r.status_code == 403

    r = await client.post(f"/api/admin/users/{org.cell_leader_a.id}/unlock",
                          headers=await token_for(org.system_admin))
    assert r.status_code == 200
    async with AsyncSessionLocal() as s:
        user = await s.get(User, org.cell_leader_a.id)
        assert user.locked_until is None and user.failed_login_attempts == 0
    # Same PIN still works
    await auth_headers(client, "CA1")


# ── Full control ─────────────────────────────────────────────────────────────

async def test_super_admin_moves_a_cell_and_its_leader_follows(client, org):
    admin = await token_for(org.system_admin)
    r = await client.patch(f"/api/admin/cells/{org.cell_a.id}", headers=admin,
                           json={"senior_cell_id": str(org.senior_cell_b.id)})
    assert r.status_code == 200, r.text
    assert r.json()["senior_cell_id"] == str(org.senior_cell_b.id)
    async with AsyncSessionLocal() as s:
        leader = await s.get(User, org.cell_leader_a.id)
        assert (leader.senior_cell_id, leader.fellowship_id, leader.zone_id) == (
            org.senior_cell_b.id, org.fellowship_b.id, org.zone_b.id)

    # Only the super admin may move units
    r = await client.patch(f"/api/admin/cells/{org.cell_b.id}", headers=await auth_headers(client, "ZB"),
                           json={"senior_cell_id": str(org.senior_cell_a.id)})
    assert r.status_code == 403


async def test_super_admin_moves_a_fellowship_to_another_zone(client, org):
    admin = await token_for(org.system_admin)
    r = await client.patch(f"/api/admin/fellowships/{org.fellowship_a.id}", headers=admin,
                           json={"zone_id": str(org.zone_b.id)})
    assert r.status_code == 200, r.text
    async with AsyncSessionLocal() as s:
        for uid in (org.pastor_a.id, org.senior_leader_a.id, org.cell_leader_a.id):
            assert (await s.get(User, uid)).zone_id == org.zone_b.id
        # The zonal admin stays with their own zone
        assert (await s.get(User, org.zonal_admin_a.id)).zone_id == org.zone_a.id


async def test_super_admin_sets_chosen_codes(client, org):
    admin = await token_for(org.system_admin)
    r = await client.patch(f"/api/admin/cells/{org.cell_a.id}", headers=admin, json={"login_code": "ga-one"})
    assert r.status_code == 200 and r.json()["login_code"] == "GA-ONE"
    r = await client.patch(f"/api/admin/cells/{org.cell_b.id}", headers=admin, json={"login_code": "GA-ONE"})
    assert r.status_code == 409
    r = await client.patch(f"/api/admin/zones/{org.zone_a.id}", headers=admin, json={"login_code": None})
    assert r.status_code == 422

    # A personal code for a person, then cleared back to their unit's code
    r = await client.patch(f"/api/admin/users/{org.pastor_a.id}", headers=admin, json={"login_code": "PASTOR-A"})
    assert r.status_code == 200 and r.json()["login_code"] == "PASTOR-A"
    await auth_headers(client, "PASTOR-A")
    r = await client.patch(f"/api/admin/users/{org.pastor_a.id}", headers=admin, json={"login_code": None})
    assert r.json()["login_code"] == "FA"

    # Zonal admins cannot choose codes
    r = await client.patch(f"/api/admin/users/{org.cell_leader_a.id}", headers=await auth_headers(client, "ZA"),
                           json={"login_code": "MINE"})
    assert r.status_code == 403


async def test_super_admin_moves_a_person_to_another_role_and_unit(client, org):
    admin = await token_for(org.system_admin)
    # Cell leader A becomes leader of cell B2 in the other zone
    r = await client.patch(f"/api/admin/users/{org.cell_leader_a.id}", headers=admin,
                           json={"cell_id": str(org.cell2_b.id)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["cell_id"] == str(org.cell2_b.id) and body["zone_id"] == str(org.zone_b.id)
    assert body["login_code"] == "CB2"
    async with AsyncSessionLocal() as s:
        from models import Cell
        assert (await s.get(Cell, org.cell_a.id)).leader_id is None
        assert (await s.get(Cell, org.cell2_b.id)).leader_id == org.cell_leader_a.id

    # Promote to senior cell leader: needs the senior cell
    r = await client.patch(f"/api/admin/users/{org.cell_leader_a.id}", headers=admin,
                           json={"role": "senior_cell_leader"})
    assert r.status_code == 422
    r = await client.patch(f"/api/admin/users/{org.cell_leader_a.id}", headers=admin,
                           json={"role": "senior_cell_leader", "senior_cell_id": str(org.senior_cell_b.id)})
    assert r.status_code == 200 and r.json()["role"] == "senior_cell_leader" and r.json()["cell_id"] is None

    # The super admin account itself cannot be moved
    r = await client.patch(f"/api/admin/users/{org.system_admin.id}", headers=admin, json={"role": "zonal_admin",
                           "zone_id": str(org.zone_a.id)})
    assert r.status_code == 400


async def test_super_admin_corrects_and_deletes_any_report(client, org):
    leader = await auth_headers(client, "CA1")
    r = await client.post("/api/reports/submit", headers=leader,
                          json=report_payload(org.cell_a.id, meeting_date=local_today().isoformat()))
    report_id = r.json()["id"]
    async with AsyncSessionLocal() as s:
        report = await s.get(CellReport, UUID(report_id))
        report.edit_count = 2
        report.review_status = "approved"
        await s.commit()

    admin = await token_for(org.system_admin)
    r = await client.patch(f"/api/reports/{report_id}", headers=admin,
                           json={"total_attendance": 31, "finance_tithes": "5000", "testimonies": " Healed ",
                                 "review_status": "pending"})
    assert r.status_code == 200, r.text
    async with AsyncSessionLocal() as s:
        report = await s.get(CellReport, UUID(report_id))
        assert report.total_attendance == 31 and report.testimonies == "Healed"
        assert report.review_status == "pending" and report.edit_count == 2
        assert float(report.finance_total) == sum(float(getattr(report, f) or 0) for f in (
            "finance_offerings", "finance_tithes", "finance_thanksgiving", "finance_seed",
            "finance_partnership", "finance_first_fruits"))

    r = await client.patch(f"/api/reports/{report_id}", headers=admin,
                           json={"meeting_date": (local_today() - timedelta(days=14)).isoformat()})
    assert r.status_code == 409

    # Pastors cannot use this; only the super admin
    r = await client.patch(f"/api/reports/{report_id}", headers=await auth_headers(client, "FA"),
                           json={"total_attendance": 1})
    assert r.status_code == 403
    r = await client.delete(f"/api/reports/{report_id}", headers=await auth_headers(client, "FA"))
    assert r.status_code == 403

    r = await client.delete(f"/api/reports/{report_id}", headers=admin)
    assert r.status_code == 200
    assert (await client.get(f"/api/reports/{report_id}", headers=admin)).status_code == 404


async def test_structure_tree_is_for_the_super_admin(client, org):
    r = await client.get("/api/admin/tree", headers=await auth_headers(client, "ZA"))
    assert r.status_code == 403
    tree = (await client.get("/api/admin/tree", headers=await token_for(org.system_admin))).json()
    assert [z["name"] for z in tree] == ["Zone A", "Zone B"]
    fa = tree[0]["fellowships"][0]
    assert fa["login_code"] == "FA" and fa["leaders"] == [org.pastor_a.name]
    sc = fa["senior_cells"][0]
    assert [c["name"] for c in sc["cells"]] == ["Cell A1", "Cell A2"]
    assert sc["cells"][0]["leaders"] == [org.cell_leader_a.name] and sc["cells"][1]["leaders"] == []
    assert tree[0]["admins"] == [org.zonal_admin_a.name]
