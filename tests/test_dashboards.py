import pytest

from tests.conftest import auth_headers, report_payload
from tests.test_reports import last_tuesday


@pytest.mark.parametrize("period", ["week", "month", "year", "all"])
async def test_dashboards_render_for_each_role(client, org, period):
    leader = await auth_headers(client, "CA1")
    assert (await client.post("/api/reports/submit", headers=leader,
                              json=report_payload(org.cell_a.id, last_tuesday()))).status_code == 200

    checks = [
        ("CA1", f"/api/dashboards/cell/{org.cell_a.id}"),
        ("SA", f"/api/dashboards/senior-cell/{org.senior_cell_a.id}"),
        ("SA", f"/api/dashboards/senior-cell/{org.senior_cell_a.id}/details?period={period}"),
        ("FA", f"/api/dashboards/fellowship/{org.fellowship_a.id}?period={period}"),
        ("FA", f"/api/dashboards/fellowship/{org.fellowship_a.id}/senior-cells"),
        ("ZA", f"/api/dashboards/zone/{org.zone_a.id}"),
    ]
    for code, url in checks:
        r = await client.get(url, headers=await auth_headers(client, code))
        assert r.status_code == 200, (url, r.text)


async def test_dashboards_enforce_scope(client, org):
    leader = await auth_headers(client, "CA1")
    for url in (f"/api/dashboards/cell/{org.cell_b.id}",
                f"/api/dashboards/fellowship/{org.fellowship_a.id}",
                f"/api/dashboards/zone/{org.zone_a.id}"):
        assert (await client.get(url, headers=leader)).status_code == 403, url


async def test_ping_leader_requires_leader_in_fellowship(client, org):
    pastor = await auth_headers(client, "FA")
    ok = await client.post(f"/api/dashboards/fellowship/{org.fellowship_a.id}/ping-leader"
                           f"?leader_id={org.cell_leader_a.id}", headers=pastor)
    assert ok.status_code == 200, ok.text
    other = await client.post(f"/api/dashboards/fellowship/{org.fellowship_a.id}/ping-leader"
                              f"?leader_id={org.cell_leader_b.id}", headers=pastor)
    assert other.status_code == 404


async def test_overview_counts_real_reports(client, org):
    from datetime import timedelta

    from utils.helpers import local_today, week_start_for

    leader = await auth_headers(client, "CA1")
    monday = week_start_for(local_today())
    r = await client.post("/api/reports/submit", headers=leader, json=report_payload(
        org.cell_a.id, monday.isoformat(), total_attendance=15, souls_won=2))
    assert r.status_code == 200, r.text

    zone = await auth_headers(client, "ZA")
    data = (await client.get(f"/api/dashboards/overview/zone/{org.zone_a.id}", headers=zone)).json()
    assert data["name"] == "Zone A"
    assert data["totals"]["attendance"] == 15 and data["totals"]["souls_won"] == 2
    assert data["totals"]["cells"] == 2 and data["totals"]["submission_rate"] == 50.0
    assert data["this_week"]["missing"] == 1
    assert data["this_week"]["missing_cells"][0]["cell_name"] == "Cell A2"
    assert data["trend"][-1] == {**data["trend"][-1], "week_start": monday.isoformat(), "attendance": 15}
    assert len(data["trend"]) == 12
    assert data["breakdown"][0]["name"] == "Fellowship A"
    assert data["review"]["pending"] == 1
    top = data["top_of_week"]
    assert top["name"] == "Fellowship A" and top["is_this_week"] and top["souls_won"] == 2

    sc = (await client.get(f"/api/dashboards/overview/senior-cell/{org.senior_cell_a.id}?period=month",
                           headers=await auth_headers(client, "SA"))).json()
    assert [g["name"] for g in sc["breakdown"]] == ["Cell A1", "Cell A2"]
    assert sc["breakdown"][0]["reports"] == 1
    assert sc["top_of_week"]["name"] == "Cell A1"

    other = await client.get(f"/api/dashboards/overview/zone/{org.zone_a.id}",
                             headers=await auth_headers(client, "ZB"))
    assert other.status_code == 403


async def test_top_of_week_falls_back_to_last_week_and_ranks(client, org):
    from datetime import timedelta

    from utils.helpers import local_today, week_start_for

    last_monday = week_start_for(local_today()) - timedelta(weeks=1)
    for code, cell, souls in (("CA1", org.cell_a, 1), ("SA", org.cell2_a, 4)):
        r = await client.post("/api/reports/submit", headers=await auth_headers(client, code),
                              json=report_payload(cell.id, last_monday.isoformat(), souls_won=souls))
        assert r.status_code == 200, r.text

    data = (await client.get(f"/api/dashboards/overview/senior-cell/{org.senior_cell_a.id}",
                             headers=await auth_headers(client, "SA"))).json()
    top = data["top_of_week"]
    assert top["name"] == "Cell A2" and not top["is_this_week"]
    assert top["week_start"] == last_monday.isoformat()


async def test_top_of_week_is_empty_without_reports(client, org):
    data = (await client.get(f"/api/dashboards/overview/zone/{org.zone_a.id}",
                             headers=await auth_headers(client, "ZA"))).json()
    assert data["top_of_week"] is None
