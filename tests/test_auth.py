import pytest
from sqlalchemy import select

from auth import generate_pin, is_weak_pin
from database import AsyncSessionLocal
from models import User
from tests.conftest import PIN, auth_headers, login


@pytest.mark.parametrize("pin", ["123456", "654321", "000000", "111111", "123123", "121212"])
def test_weak_pins_rejected(pin):
    assert is_weak_pin(pin)


def test_generated_pins_are_strong_and_varied():
    pins = {generate_pin() for _ in range(200)}
    assert len(pins) > 190
    assert all(len(p) == 6 and p.isdigit() and not is_weak_pin(p) for p in pins)


async def test_login_with_unit_code_returns_names(client, org):
    r = await login(client, "CA1")
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["role"] == "cell_leader"
    assert user["cell_name"] == "Cell A1"
    assert user["fellowship_name"] == "Fellowship A"
    assert user["zone_name"] == "Zone A"
    assert user["must_change_pin"] is False


async def test_login_code_is_case_insensitive(client, org):
    assert (await login(client, "  ca1 ")).status_code == 200


async def test_wrong_pin_and_unknown_code_look_the_same(client, org):
    wrong = await login(client, "CA1", "999999")
    unknown = await login(client, "NOPE", PIN)
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_account_locks_after_repeated_failures(client, org):
    for _ in range(5):
        assert (await login(client, "CA1", "999999")).status_code == 401
    r = await login(client, "CA1", PIN)  # correct PIN, but locked
    assert r.status_code == 429


async def test_ip_throttle(client, org, monkeypatch):
    from routers import auth as auth_router

    monkeypatch.setattr(auth_router.login_ip_limiter, "max_events", 3)
    for _ in range(3):
        await login(client, "UNKNOWN", PIN)
    assert (await login(client, "CA1", PIN)).status_code == 429


async def _force_pin_change(user_id):
    async with AsyncSessionLocal() as s:
        user = await s.get(User, user_id)
        user.must_change_pin = True
        await s.commit()


async def test_pin_change_required_flow(client, org):
    await _force_pin_change(org.cell_leader_a.id)
    r = await login(client, "CA1")
    assert r.status_code == 200
    assert r.json()["user"]["must_change_pin"] is True
    old = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # Everything except /auth/me and /auth/change-pin is blocked
    blocked = await client.get("/api/reports", headers=old)
    assert blocked.status_code == 403 and blocked.json()["detail"] == "PIN_CHANGE_REQUIRED"
    assert (await client.get("/api/auth/me", headers=old)).status_code == 200

    weak = await client.post("/api/auth/change-pin", headers=old,
                             json={"current_pin": PIN, "new_pin": "123456"})
    assert weak.status_code == 400

    wrong = await client.post("/api/auth/change-pin", headers=old,
                              json={"current_pin": "999999", "new_pin": "730184"})
    assert wrong.status_code == 400

    ok = await client.post("/api/auth/change-pin", headers=old,
                           json={"current_pin": PIN, "new_pin": "730184"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["user"]["must_change_pin"] is False
    new = {"Authorization": f"Bearer {ok.json()['access_token']}"}

    # Old token revoked, new token works, new PIN works
    assert (await client.get("/api/reports", headers=old)).status_code == 401
    assert (await client.get("/api/reports", headers=new)).status_code == 200
    assert (await login(client, "CA1", "730184")).status_code == 200
    assert (await login(client, "CA1", PIN)).status_code == 401


async def test_invalid_tokens_rejected(client, org):
    for header in ("", "Bearer", "Bearer abc.def.ghi", "Basic abc"):
        r = await client.get("/api/auth/me", headers={"Authorization": header} if header else {})
        assert r.status_code == 401


async def test_deactivated_user_token_stops_working(client, org):
    headers = await auth_headers(client, "CA1")
    admin = await auth_headers(client, "ZA")
    r = await client.delete(f"/api/admin/users/{org.cell_leader_a.id}", headers=admin)
    assert r.status_code == 200
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 401


async def test_reset_pin_hierarchy(client, org):
    pastor = await auth_headers(client, "FA")
    r = await client.post(f"/api/admin/users/{org.cell_leader_a.id}/reset-pin", headers=pastor)
    assert r.status_code == 200, r.text
    new_pin = r.json()["initial_pin"]
    assert len(new_pin) == 6 and new_pin != PIN
    assert r.json()["login_code"] == "CA1"

    # Old PIN no longer works; new one does and requires a change
    assert (await login(client, "CA1", PIN)).status_code == 401
    r = await login(client, "CA1", new_pin)
    assert r.status_code == 200 and r.json()["user"]["must_change_pin"] is True

    # Pastor can't reset someone in another fellowship, or a peer/superior
    assert (await client.post(f"/api/admin/users/{org.cell_leader_b.id}/reset-pin",
                              headers=pastor)).status_code == 403
    assert (await client.post(f"/api/admin/users/{org.zonal_admin_a.id}/reset-pin",
                              headers=pastor)).status_code == 403

    # Cell leaders can't reset anyone
    leader_b = await auth_headers(client, "CB1")
    assert (await client.post(f"/api/admin/users/{org.pastor_b.id}/reset-pin",
                              headers=leader_b)).status_code == 403


async def test_user_settings_endpoint(client, org):
    headers = await auth_headers(client, "CA1")
    r = await client.put("/api/users/me/settings", headers=headers,
                         json={"preferred_locale": "fr", "preferred_currency": "XAF"})
    assert r.status_code == 200, r.text
    r = await client.get("/api/users/me/settings", headers=headers)
    assert r.json() == {"preferred_locale": "fr", "preferred_currency": "XAF"}
    bad = await client.put("/api/users/me/settings", headers=headers,
                           json={"preferred_currency": "francs"})
    assert bad.status_code == 422
