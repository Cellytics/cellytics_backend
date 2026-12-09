"""Edits, reviews, offline retries and the reporting rules around them.

Reports here are for the week of Monday 16 November 2026, and the clock is
fixed with `at`, so the deadline (end of Saturday 21 November) is testable.
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

import services.report_service as report_service
from database import AsyncSessionLocal
from models import CellReport, Notification
from tests.conftest import auth_headers, report_payload

MEETING = "2026-11-16"  # a Monday
WEDNESDAY = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
SATURDAY_NIGHT = datetime(2026, 11, 21, 22, 30, tzinfo=timezone.utc)  # 23:30 WAT
SUNDAY = datetime(2026, 11, 22, 8, 0, tzinfo=timezone.utc)


@pytest.fixture
def at(monkeypatch):
    def set_now(moment: datetime):
        monkeypatch.setattr(report_service, "utcnow", lambda: moment)
    set_now(WEDNESDAY)
    return set_now


async def submit(client, headers, cell_id, **overrides):
    r = await client.post("/api/reports/submit", headers=headers,
                          json=report_payload(cell_id, MEETING, **overrides))
    assert r.status_code == 200, r.text
    return r.json()


# ── Deadline ─────────────────────────────────────────────────────────────────

async def test_on_time_until_end_of_saturday(client, org, at):
    headers = await auth_headers(client, "CA1")
    at(SATURDAY_NIGHT)
    report = await submit(client, headers, org.cell_a.id)
    assert report["status"] == "submitted"
    assert report["submission_deadline"].startswith("2026-11-22T00:00:00")


async def test_late_from_sunday(client, org, at):
    headers = await auth_headers(client, "CA1")
    at(SUNDAY)
    assert (await submit(client, headers, org.cell_a.id))["status"] == "late"


# ── Oblation, currency, offline retries ──────────────────────────────────────

async def test_oblation_from_old_apps_counts_as_offerings(client, org, at):
    headers = await auth_headers(client, "CA1")
    report = await submit(client, headers, org.cell_a.id, finance_offerings=1000,
                          finance_oblation=500, finance_tithes=0, currency="NGN")
    detail = (await client.get(f"/api/reports/{report['id']}", headers=headers)).json()
    assert detail["finance_offerings"] == 1500
    assert detail["finance_total"] == 1500
    assert detail["currency"] == "NGN"
    assert "finance_oblation" not in detail


async def test_retry_with_same_client_id_returns_the_stored_report(client, org, at):
    headers = await auth_headers(client, "CA1")
    first = await submit(client, headers, org.cell_a.id, client_id="offline-abc-123",
                         synced_from_offline=True)
    again = await client.post("/api/reports/submit", headers=headers, json=report_payload(
        org.cell_a.id, MEETING, client_id="offline-abc-123"))
    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    async with AsyncSessionLocal() as s:
        reports = (await s.execute(select(CellReport))).scalars().all()
    assert len(reports) == 1 and reports[0].synced_from_offline


# ── Photos must be from the meeting week ─────────────────────────────────────

def photo(taken_at, source="gallery"):
    return {"url": "https://photos.example/x.jpg", "taken_at": taken_at, "source": source}


async def test_photo_from_meeting_week_is_accepted(client, org, at):
    headers = await auth_headers(client, "CA1")
    report = await submit(client, headers, org.cell_a.id,
                          photos=[photo("2026-11-16T18:30:00+01:00", "camera")])
    detail = (await client.get(f"/api/reports/{report['id']}", headers=headers)).json()
    assert detail["photos"][0]["source"] == "camera"
    assert detail["photo_urls"] == ["https://photos.example/x.jpg"]


async def test_photo_from_another_week_is_rejected(client, org, at):
    headers = await auth_headers(client, "CA1")
    r = await client.post("/api/reports/submit", headers=headers, json=report_payload(
        org.cell_a.id, MEETING, photos=[photo("2026-10-02T10:00:00+01:00")]))
    assert r.status_code == 422
    assert "outside the meeting week" in r.json()["detail"]


# ── Edits ────────────────────────────────────────────────────────────────────

async def test_leader_can_edit_twice_before_sunday(client, org, at):
    headers = await auth_headers(client, "CA1")
    report = await submit(client, headers, org.cell_a.id)
    assert report["edits_remaining"] == 2

    for attendance, remaining in ((20, 1), (21, 0)):
        r = await client.put(f"/api/reports/{report['id']}", headers=headers,
                             json=report_payload(org.cell_a.id, MEETING, total_attendance=attendance))
        assert r.status_code == 200, r.text
        assert r.json()["edits_remaining"] == remaining

    third = await client.put(f"/api/reports/{report['id']}", headers=headers,
                             json=report_payload(org.cell_a.id, MEETING, total_attendance=22))
    assert third.status_code == 409
    detail = (await client.get(f"/api/reports/{report['id']}", headers=headers)).json()
    assert detail["total_attendance"] == 21


async def test_no_edits_after_the_deadline(client, org, at):
    headers = await auth_headers(client, "CA1")
    report = await submit(client, headers, org.cell_a.id)
    at(SUNDAY)
    r = await client.put(f"/api/reports/{report['id']}", headers=headers,
                         json=report_payload(org.cell_a.id, MEETING, total_attendance=30))
    assert r.status_code == 409
    assert "Saturday" in r.json()["detail"]


async def test_edit_cannot_move_report_to_another_week(client, org, at):
    headers = await auth_headers(client, "CA1")
    report = await submit(client, headers, org.cell_a.id)
    r = await client.put(f"/api/reports/{report['id']}", headers=headers,
                         json=report_payload(org.cell_a.id, "2026-11-10"))
    assert r.status_code == 409


async def test_other_cells_leader_cannot_edit(client, org, at):
    report = await submit(client, await auth_headers(client, "CA1"), org.cell_a.id)
    r = await client.put(f"/api/reports/{report['id']}", headers=await auth_headers(client, "CB1"),
                         json=report_payload(org.cell_a.id, MEETING))
    assert r.status_code == 403


# ── Review ───────────────────────────────────────────────────────────────────

async def test_pastor_requests_changes_and_leader_is_told(client, org, at):
    leader = await auth_headers(client, "CA1")
    report = await submit(client, leader, org.cell_a.id)

    pastor = await auth_headers(client, "FA")
    r = await client.post(f"/api/reports/{report['id']}/review", headers=pastor,
                          json={"action": "request_changes", "remark": "Attendance looks too low"})
    assert r.status_code == 200, r.text
    assert r.json()["review_status"] == "changes_requested"
    assert r.json()["leader_notified"] is True

    inbox = (await client.get("/api/notifications", headers=leader)).json()
    message = inbox["notifications"][0]
    assert message["type"] == "report_review"
    assert "Attendance looks too low" in message["message"]
    assert message["data"]["report_id"] == report["id"]

    # The correction is allowed even after the deadline, and puts the report
    # back in the review queue.
    at(SUNDAY)
    r = await client.put(f"/api/reports/{report['id']}", headers=leader,
                         json=report_payload(org.cell_a.id, MEETING, total_attendance=40))
    assert r.status_code == 200, r.text
    detail = (await client.get(f"/api/reports/{report['id']}", headers=leader)).json()
    assert detail["review_status"] == "pending"
    assert detail["review_remark"] == "Attendance looks too low"


async def test_approved_report_is_locked(client, org, at):
    leader = await auth_headers(client, "CA1")
    report = await submit(client, leader, org.cell_a.id)
    r = await client.post(f"/api/reports/{report['id']}/review",
                          headers=await auth_headers(client, "SA"), json={"action": "approve"})
    assert r.status_code == 200
    assert r.json()["reviewed_by_name"]

    async with AsyncSessionLocal() as s:
        kinds = (await s.execute(select(Notification.type))).scalars().all()
    assert kinds == ["report_approved"]

    r = await client.put(f"/api/reports/{report['id']}", headers=leader,
                         json=report_payload(org.cell_a.id, MEETING))
    assert r.status_code == 409
    assert "approved" in r.json()["detail"]


async def test_request_changes_needs_a_remark(client, org, at):
    report = await submit(client, await auth_headers(client, "CA1"), org.cell_a.id)
    r = await client.post(f"/api/reports/{report['id']}/review",
                          headers=await auth_headers(client, "FA"),
                          json={"action": "request_changes", "remark": "  "})
    assert r.status_code == 422


async def test_leaders_and_other_fellowships_cannot_review(client, org, at):
    report = await submit(client, await auth_headers(client, "CA1"), org.cell_a.id)
    for code, expected in (("CA1", 403), ("FB", 403)):
        r = await client.post(f"/api/reports/{report['id']}/review",
                              headers=await auth_headers(client, code), json={"action": "approve"})
        assert r.status_code == expected, code


async def test_review_status_filter(client, org, at):
    report = await submit(client, await auth_headers(client, "CA1"), org.cell_a.id)
    pastor = await auth_headers(client, "FA")
    pending = (await client.get("/api/reports?review_status=pending", headers=pastor)).json()
    assert [r["id"] for r in pending["reports"]] == [report["id"]]
    await client.post(f"/api/reports/{report['id']}/review", headers=pastor, json={"action": "approve"})
    pending = (await client.get("/api/reports?review_status=pending", headers=pastor)).json()
    assert pending["count"] == 0


# ── PDF ──────────────────────────────────────────────────────────────────────

async def test_report_pdf(client, org, at):
    leader = await auth_headers(client, "CA1")
    report = await submit(client, leader, org.cell_a.id, testimonies="God is good")
    r = await client.get(f"/api/reports/{report['id']}/pdf", headers=leader)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert "attachment" in r.headers["content-disposition"]

    other = await client.get(f"/api/reports/{report['id']}/pdf", headers=await auth_headers(client, "CB1"))
    assert other.status_code == 403
