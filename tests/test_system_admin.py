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
