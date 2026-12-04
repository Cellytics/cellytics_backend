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
