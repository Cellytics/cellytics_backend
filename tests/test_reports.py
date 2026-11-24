from datetime import date, timedelta

from sqlalchemy import select

from database import AsyncSessionLocal
from models import Cell, CellReport, Notification
from tests.conftest import auth_headers, report_payload


def last_tuesday() -> str:
    today = date.today()
    return (today - timedelta(days=(today.weekday() - 1) % 7 or 7)).isoformat()


async def test_cell_leader_submits_for_own_cell(client, org):
    headers = await auth_headers(client, "CA1")
    payload = report_payload(org.cell_a.id, last_tuesday(),
                             week_start_date="2000-01-03",  # ignored: derived server-side
                             pastors_remarks="leader should not set this",
                             finance_offerings=0.1, finance_tithes=0.2)
    r = await client.post("/api/reports/submit", headers=headers, json=payload)
    assert r.status_code == 200, r.text
    report_id = r.json()["id"]

    detail = (await client.get(f"/api/reports/{report_id}", headers=headers)).json()
    meeting = date.fromisoformat(payload["meeting_date"])
    assert detail["week_start_date"] == (meeting - timedelta(days=meeting.weekday())).isoformat()
    assert detail["pastors_remarks"] is None
    assert detail["finance_total"] == 0.3
    assert detail["cell_name"] == "Cell A1"


async def test_cannot_submit_for_other_cell(client, org):
    headers = await auth_headers(client, "CA1")
    r = await client.post("/api/reports/submit", headers=headers,
                          json=report_payload(org.cell_b.id, last_tuesday()))
    assert r.status_code == 403


async def test_duplicate_submission_returns_existing_id(client, org):
    headers = await auth_headers(client, "CA1")
    first = await client.post("/api/reports/submit", headers=headers,
                              json=report_payload(org.cell_a.id, last_tuesday()))
    again = await client.post("/api/reports/submit", headers=headers,
                              json=report_payload(org.cell_a.id, last_tuesday()))
    assert again.status_code == 409
    assert again.json()["report_id"] == first.json()["id"]
    assert isinstance(again.json()["detail"], str)


async def test_validation_rejects_bad_numbers_and_future_dates(client, org):
    headers = await auth_headers(client, "CA1")
    for overrides in ({"total_attendance": -1}, {"finance_tithes": -5},
                      {"photo_urls": ["http://insecure.example/x.jpg"]},
                      {"meeting_date": (date.today() + timedelta(days=10)).isoformat()}):
        payload = report_payload(org.cell_a.id, last_tuesday())
        payload.update(overrides)
        r = await client.post("/api/reports/submit", headers=headers, json=payload)
        assert r.status_code == 422, (overrides, r.text)


async def test_report_scoping(client, org):
    a = await auth_headers(client, "CA1")
    b = await auth_headers(client, "CB1")
    r = await client.post("/api/reports/submit", headers=a,
                          json=report_payload(org.cell_a.id, last_tuesday()))
    report_id = r.json()["id"]
    await client.post("/api/reports/submit", headers=b,
                      json=report_payload(org.cell_b.id, last_tuesday()))

    # Each leader sees only their own
    assert {x["cell_name"] for x in (await client.get("/api/reports", headers=a)).json()["reports"]} == {"Cell A1"}
    # Foreign report is 403, not 500
    assert (await client.get(f"/api/reports/{report_id}", headers=b)).status_code == 403
    # Filtering by a foreign cell is 403, not 500
    assert (await client.get(f"/api/reports?cell_id={org.cell_a.id}", headers=b)).status_code == 403

    # Zone admin sees their zone only; system admin sees both
    za = await auth_headers(client, "ZA")
    assert (await client.get("/api/reports", headers=za)).json()["count"] == 1
    from tests.conftest import token_for
    sa = await token_for(org.system_admin)
    assert (await client.get("/api/reports", headers=sa)).json()["count"] == 2


async def test_pastor_adds_remarks_but_leader_cannot(client, org):
    leader = await auth_headers(client, "CA1")
    report_id = (await client.post("/api/reports/submit", headers=leader,
                                   json=report_payload(org.cell_a.id, last_tuesday()))).json()["id"]
    body = {"pastors_remarks": "Well done"}
    assert (await client.patch(f"/api/reports/{report_id}/pastors-remarks",
                               headers=leader, json=body)).status_code == 403
    pastor = await auth_headers(client, "FA")
    r = await client.patch(f"/api/reports/{report_id}/pastors-remarks", headers=pastor, json=body)
    assert r.status_code == 200 and r.json()["pastors_remarks"] == "Well done"
    other_pastor = await auth_headers(client, "FB")
    assert (await client.patch(f"/api/reports/{report_id}/pastors-remarks",
                               headers=other_pastor, json=body)).status_code == 403


async def test_csv_export(client, org):
    leader = await auth_headers(client, "CA1")
    await client.post("/api/reports/submit", headers=leader,
                      json=report_payload(org.cell_a.id, last_tuesday()))
    assert (await client.get("/api/reports/export.csv", headers=leader)).status_code == 403
    pastor = await auth_headers(client, "FA")
    r = await client.get("/api/reports/export.csv", headers=pastor)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("meeting_date,") and len(lines) == 2 and "Cell A1" in lines[1]


async def test_nudge_by_senior_cell_leader_creates_notification(client, org):
    scl = await auth_headers(client, "SA")
    r = await client.post(f"/api/notifications/send-nudge/{org.cell_a.id}", headers=scl,
                          json={"message": "Please submit your report"})
    assert r.status_code == 200, r.text
    assert r.json()["pushed"] is False  # Firebase not configured

    leader = await auth_headers(client, "CA1")
    inbox = (await client.get("/api/notifications", headers=leader)).json()
    assert inbox["unread_count"] == 1
    note_id = inbox["notifications"][0]["id"]
    assert (await client.post(f"/api/notifications/{note_id}/read", headers=leader)).status_code == 200
    assert (await client.get("/api/notifications", headers=leader)).json()["unread_count"] == 0

    # Can't nudge outside your scope
    assert (await client.post(f"/api/notifications/send-nudge/{org.cell_b.id}", headers=scl,
                              json={"message": "x"})).status_code == 403


async def test_fcm_token_both_paths_and_formats(client, org):
    headers = await auth_headers(client, "CA1")
    assert (await client.post("/api/notifications/fcm-token?fcm_token=abc",
                              headers=headers)).status_code == 200
    assert (await client.post("/api/users/fcm-token", headers=headers,
                              json={"fcm_token": "def"})).status_code == 200
