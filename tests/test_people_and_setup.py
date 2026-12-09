"""Cell members, profile editing, photo storage, one-step setup, reminders."""

import io
from datetime import date

from PIL import Image
from sqlalchemy import select

from database import AsyncSessionLocal
from models import Cell, CellReport, Notification, SeniorCell, User
from services.reminder_service import send_report_reminders, should_remind
from tests.conftest import auth_headers, login


# ── Members ──────────────────────────────────────────────────────────────────

async def test_leader_manages_cell_members(client, org):
    headers = await auth_headers(client, "CA1")
    base = f"/api/cells/{org.cell_a.id}/members"

    r = await client.post(base, headers=headers, json={"name": " Grace N. ", "phone": "+237677111222"})
    assert r.status_code == 201, r.text
    member = r.json()
    assert member["name"] == "Grace N."

    r = await client.patch(f"{base}/{member['id']}", headers=headers, json={"name": "Grace Ndi"})
    assert r.json()["name"] == "Grace Ndi"

    listed = (await client.get(base, headers=headers)).json()
    assert [m["name"] for m in listed["members"]] == ["Grace Ndi"]

    assert (await client.delete(f"{base}/{member['id']}", headers=headers)).status_code == 200
    assert (await client.get(base, headers=headers)).json()["count"] == 0


async def test_members_are_private_to_the_cell(client, org):
    r = await client.post(f"/api/cells/{org.cell_a.id}/members",
                          headers=await auth_headers(client, "CB1"), json={"name": "X"})
    assert r.status_code == 403
    # The senior cell leader above the cell can manage its members.
    r = await client.post(f"/api/cells/{org.cell_a.id}/members",
                          headers=await auth_headers(client, "SA"), json={"name": "Y"})
    assert r.status_code == 201


# ── Profile ──────────────────────────────────────────────────────────────────

async def test_user_edits_own_profile(client, org):
    headers = await auth_headers(client, "CA1")
    r = await client.patch("/api/users/me", headers=headers, json={
        "name": "Emmanuel Tabi", "phone": "+237 690 00 11 22", "email": "Emma@Example.com",
        "photo_url": "https://photos.example/me.jpg",
    })
    assert r.status_code == 200, r.text
    me = r.json()
    assert (me["name"], me["email"], me["photo_url"]) == (
        "Emmanuel Tabi", "emma@example.com", "https://photos.example/me.jpg")

    async with AsyncSessionLocal() as s:
        cell = await s.get(Cell, org.cell_a.id)
    assert cell.leader_name == "Emmanuel Tabi"


async def test_phone_must_stay_unique(client, org):
    r = await client.patch("/api/users/me", headers=await auth_headers(client, "CA1"),
                           json={"phone": org.pastor_a.phone})
    assert r.status_code == 409


# ── Photos ───────────────────────────────────────────────────────────────────

def jpeg(size=(2400, 1800)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (200, 170, 90)).save(out, "JPEG", quality=95)
    return out.getvalue()


async def test_photo_upload_without_external_storage(client, org):
    headers = await auth_headers(client, "CA1")
    r = await client.post("/api/uploads/report-photo", headers=headers,
                          files={"file": ("meeting.jpg", jpeg(), "image/jpeg")})
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert "/api/photos/" in url

    served = await client.get(url.replace("http://test", ""))
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(served.content)) as im:
        assert max(im.size) == 1600  # scaled down for storage


async def test_photo_upload_to_appwrite(client, org, monkeypatch):
    """Production stores photos in Appwrite: check the request it receives."""
    import httpx

    from config import get_settings
    from routers import uploads

    settings = get_settings().model_copy(update={
        "appwrite_endpoint": "https://appwrite.test/v1", "appwrite_project_id": "proj",
        "appwrite_api_key": "key", "appwrite_bucket_id": "bucket",
    })
    monkeypatch.setattr(uploads, "get_settings", lambda: settings)

    seen = {}

    def appwrite(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["project"] = request.headers["X-Appwrite-Project"]
        seen["type"] = request.headers["content-type"]
        seen["body"] = request.read()
        return httpx.Response(201, json={"$id": "ok"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(uploads.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(appwrite), **kw))

    r = await client.post("/api/uploads/report-photo", headers=await auth_headers(client, "CA1"),
                          files={"file": ("meeting.jpg", jpeg((800, 600)), "image/jpeg")})
    assert r.status_code == 200, r.text
    assert seen["url"] == "https://appwrite.test/v1/storage/buckets/bucket/files"
    assert seen["project"] == "proj"
    assert seen["type"].startswith("multipart/form-data")
    body = seen["body"]
    assert b'name="fileId"' in body
    assert b'name="permissions[]"' in body and b'read("any")' in body
    assert b'name="file"; filename=' in body
    assert r.json()["url"].startswith("https://appwrite.test/v1/storage/buckets/bucket/files/")


async def test_photo_upload_falls_back_when_appwrite_is_blocked(client, org, monkeypatch):
    """A blocked or unreachable Appwrite must not leave reports stuck on phones."""
    import httpx

    from config import get_settings
    from routers import uploads

    settings = get_settings().model_copy(update={
        "appwrite_endpoint": "https://appwrite.test/v1", "appwrite_project_id": "proj",
        "appwrite_api_key": "key", "appwrite_bucket_id": "bucket",
    })
    monkeypatch.setattr(uploads, "get_settings", lambda: settings)

    def blocked(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "Access to this resource is blocked.",
                                         "code": 403, "type": "general_resource_blocked"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(uploads.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(blocked), **kw))

    r = await client.post("/api/uploads/report-photo", headers=await auth_headers(client, "CA1"),
                          files={"file": ("meeting.jpg", jpeg((800, 600)), "image/jpeg")})
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert "/api/photos/" in url
    served = await client.get(url.replace("http://test", ""))
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"


def _r2_settings(monkeypatch):
    from config import get_settings
    from routers import uploads

    settings = get_settings().model_copy(update={
        "r2_account_id": "acct", "r2_access_key_id": "id", "r2_secret_access_key": "secret",
        "r2_bucket": "cellytics-photos", "r2_public_url": "https://pub-test.r2.dev/",
    })
    monkeypatch.setattr(uploads, "get_settings", lambda: settings)
    return uploads


async def test_photo_upload_to_r2(client, org, monkeypatch):
    uploads = _r2_settings(monkeypatch)
    calls = []

    class FakeR2:
        def put_object(self, **kw):
            calls.append(kw)

    monkeypatch.setattr(uploads, "_r2_client", lambda *a: FakeR2())

    r = await client.post("/api/uploads/report-photo", headers=await auth_headers(client, "CA1"),
                          files={"file": ("meeting.jpg", jpeg((800, 600)), "image/jpeg")})
    assert r.status_code == 200, r.text
    [put] = calls
    assert put["Bucket"] == "cellytics-photos"
    assert put["ContentType"] == "image/jpeg"
    assert put["Key"].startswith("photos/") and put["Key"].endswith(".jpg")
    assert put["Body"][:3] == b"\xff\xd8\xff"
    assert r.json()["url"] == f"https://pub-test.r2.dev/{put['Key']}"


async def test_photo_upload_falls_back_when_r2_fails(client, org, monkeypatch):
    from botocore.exceptions import ClientError

    uploads = _r2_settings(monkeypatch)

    class BrokenR2:
        def put_object(self, **kw):
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "denied"}}, "PutObject")

    monkeypatch.setattr(uploads, "_r2_client", lambda *a: BrokenR2())

    r = await client.post("/api/uploads/report-photo", headers=await auth_headers(client, "CA1"),
                          files={"file": ("meeting.jpg", jpeg((800, 600)), "image/jpeg")})
    assert r.status_code == 200, r.text
    assert "/api/photos/" in r.json()["url"]


async def test_pdf_only_fetches_photos_from_our_storage(monkeypatch):
    uploads = _r2_settings(monkeypatch)
    fetched = []

    class FakeClient:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url):
            fetched.append(url)

            class R:
                status_code = 200
                content = b"img"
            return R()

    monkeypatch.setattr(uploads.httpx, "AsyncClient", FakeClient)
    assert await uploads.load_photo_bytes(None, "https://pub-test.r2.dev/photos/2026/12/a.jpg") == b"img"
    assert await uploads.load_photo_bytes(None, "https://evil.example/photos/a.jpg") is None
    assert fetched == ["https://pub-test.r2.dev/photos/2026/12/a.jpg"]


async def test_upload_rejects_non_images(client, org):
    r = await client.post("/api/uploads/photo", headers=await auth_headers(client, "CA1"),
                          files={"file": ("x.txt", b"not an image at all", "text/plain")})
    assert r.status_code == 415


# ── One-step setup ───────────────────────────────────────────────────────────

async def test_pastor_sets_up_senior_cells_and_cells(client, org):
    r = await client.post("/api/admin/structure", headers=await auth_headers(client, "FA"), json={
        "fellowship_id": str(org.fellowship_a.id),
        "senior_cells": [{
            "name": "Zoe", "leader_name": "Bro. Kim", "leader_phone": "+237699000001",
            "cells": [{"name": "Zoe 1", "leader_name": "Sis. Ada", "leader_phone": "+237699000002"},
                      {"name": "Zoe 2"}],
        }, {
            "id": str(org.senior_cell_a.id),
            "cells": [{"name": "Senior A3", "leader_phone": "+237699000003"}],
        }],
    })
    assert r.status_code == 200, r.text
    issued = r.json()
    assert [(i["unit_type"], i["unit_name"]) for i in issued] == [
        ("senior_cell", "Zoe"), ("cell", "Zoe 1"), ("cell", "Zoe 2"), ("cell", "Senior A3")]
    assert issued[0]["initial_pin"] and issued[2]["initial_pin"] is None

    # The new cell leader can sign in with the issued code and PIN.
    r = await login(client, issued[1]["login_code"], issued[1]["initial_pin"])
    assert r.status_code == 200
    assert r.json()["user"]["must_change_pin"] is True


async def test_setup_is_all_or_nothing(client, org):
    r = await client.post("/api/admin/structure", headers=await auth_headers(client, "FA"), json={
        "fellowship_id": str(org.fellowship_a.id),
        "senior_cells": [{"name": "New SC", "cells": [
            {"name": "N1", "leader_phone": "+237699000009"},
            {"name": "N2", "leader_phone": "+237699000009"},
        ]}],
    })
    assert r.status_code == 409
    async with AsyncSessionLocal() as s:
        assert not (await s.execute(select(SeniorCell).where(SeniorCell.name == "New SC"))).first()


async def test_senior_cell_leader_adds_cells_only_to_own_senior_cell(client, org):
    headers = await auth_headers(client, "SA")
    ok = await client.post("/api/admin/structure", headers=headers, json={
        "fellowship_id": str(org.fellowship_a.id),
        "senior_cells": [{"id": str(org.senior_cell_a.id), "cells": [{"name": "A9"}]}],
    })
    assert ok.status_code == 200, ok.text
    new_sc = await client.post("/api/admin/structure", headers=headers, json={
        "fellowship_id": str(org.fellowship_a.id), "senior_cells": [{"name": "Mine now"}],
    })
    assert new_sc.status_code == 403
    other = await client.post("/api/admin/structure", headers=headers, json={
        "fellowship_id": str(org.fellowship_b.id),
        "senior_cells": [{"id": str(org.senior_cell_b.id), "cells": [{"name": "B9"}]}],
    })
    assert other.status_code == 403


# ── Reminders ────────────────────────────────────────────────────────────────

def test_reminder_days():
    tuesday, saturday, sunday, monday = (date(2026, 12, d) for d in (8, 12, 13, 7))
    assert should_remind("monday", tuesday) and should_remind("monday", saturday)
    assert not should_remind("monday", sunday) and not should_remind("monday", monday)
    assert not should_remind("thursday", tuesday)


async def test_reminders_go_to_leaders_without_a_report_once_a_day(client, org):
    tuesday = date(2026, 12, 8)
    async with AsyncSessionLocal() as s:
        s.add(CellReport(cell_id=org.cell_b.id, submitted_by_id=org.cell_leader_b.id,
                         meeting_date=date(2026, 12, 7), week_start_date=date(2026, 12, 7),
                         week_end_date=date(2026, 12, 13), submission_deadline=tuesday,
                         status="submitted", total_attendance=5))
        await s.commit()
        assert await send_report_reminders(s, tuesday) == 1
        assert await send_report_reminders(s, tuesday) == 0
        reminded = (await s.execute(
            select(User.phone).join(Notification, Notification.user_id == User.id)
        )).scalars().all()
    # Cell A1's leader has no report; B1 has one; A2/B2 have no leader.
    assert reminded == [org.cell_leader_a.phone]
