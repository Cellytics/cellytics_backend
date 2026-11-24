"""Test setup: the real app against a throwaway SQLite database.

Postgres-only column types are mapped to SQLite equivalents below. These tests
cover API behaviour and access rules; Postgres-specific behaviour (migrations,
JSONB operators) is not exercised here.
"""

import os
import tempfile
import uuid
from pathlib import Path

_DB_FILE = Path(tempfile.mkdtemp()) / "test.db"
os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=f"sqlite+aiosqlite:///{_DB_FILE.as_posix()}",
    DB_SSL="false",
    JWT_SECRET_KEY="test-secret-key-that-is-long-enough-123456",
    REQUIRE_PIN_CHANGE="true",
    KEEPALIVE_URL="",
)

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB, UUID  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(UUID, "sqlite")
def _uuid_sqlite(type_, compiler, **kw):
    return "CHAR(32)"


from auth import hash_pin  # noqa: E402
from database import AsyncSessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models import Base, Cell, Fellowship, SeniorCell, User, Zone  # noqa: E402
from routers.auth import login_ip_limiter  # noqa: E402

PIN = "482916"


@pytest.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    login_ip_limiter.reset()
    yield


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class Org:
    """Two zones, each with one fellowship -> senior cell -> two cells, plus a
    user for every role. All users have PIN `PIN` and have already changed it."""


async def _user(session, role, phone, name=None, must_change_pin=False, **units):
    user = User(phone=phone, name=name or f"{role} {phone[-3:]}", role=role,
                pin_hash=hash_pin(PIN), must_change_pin=must_change_pin, is_active=True, **units)
    session.add(user)
    await session.flush()
    return user


@pytest.fixture
async def org():
    o = Org()
    async with AsyncSessionLocal() as s:
        for n, suffix in ((1, "A"), (2, "B")):
            zone = Zone(name=f"Zone {suffix}", login_code=f"Z{suffix}")
            s.add(zone)
            await s.flush()
            fellowship = Fellowship(name=f"Fellowship {suffix}", zone_id=zone.id, login_code=f"F{suffix}")
            s.add(fellowship)
            await s.flush()
            sc = SeniorCell(name=f"Senior {suffix}", fellowship_id=fellowship.id, login_code=f"S{suffix}")
            s.add(sc)
            await s.flush()
            cell1 = Cell(name=f"Cell {suffix}1", senior_cell_id=sc.id, login_code=f"C{suffix}1")
            cell2 = Cell(name=f"Cell {suffix}2", senior_cell_id=sc.id, login_code=f"C{suffix}2")
            s.add_all([cell1, cell2])
            await s.flush()

            base = f"+2376700{n}"
            zonal = await _user(s, "zonal_admin", base + "001", zone_id=zone.id)
            pastor = await _user(s, "fellowship_pastor", base + "002", zone_id=zone.id,
                                 fellowship_id=fellowship.id)
            scl = await _user(s, "senior_cell_leader", base + "003", zone_id=zone.id,
                              fellowship_id=fellowship.id, senior_cell_id=sc.id)
            cl = await _user(s, "cell_leader", base + "004", zone_id=zone.id,
                             fellowship_id=fellowship.id, senior_cell_id=sc.id, cell_id=cell1.id)
            cell1.leader_id = cl.id
            fellowship.pastor_id = pastor.id
            sc.leader_id = scl.id
            for attr, value in dict(zone=zone, fellowship=fellowship, senior_cell=sc, cell=cell1,
                                    cell2=cell2, zonal_admin=zonal, pastor=pastor,
                                    senior_leader=scl, cell_leader=cl).items():
                setattr(o, f"{attr}_{suffix.lower()}", value)

        o.system_admin = await _user(s, "system_admin", "+237670000999")
        await s.commit()
    return o


async def login(client, code, pin=PIN):
    return await client.post("/api/auth/login", json={"code": code, "pin": pin})


async def auth_headers(client, code, pin=PIN):
    r = await login(client, code, pin)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def token_for(user: User) -> dict:
    from auth import create_access_token
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.token_version or 0)}"}


def report_payload(cell_id, meeting_date="2026-11-17", **overrides):
    data = {
        "cell_id": str(cell_id),
        "meeting_date": meeting_date,
        "meeting_week": "Week 3",
        "meeting_type": "Bible Study",
        "meeting_duration": 90,
        "total_attendance": 12,
        "first_timers": 2,
        "finance_offerings": 1500.5,
        "finance_tithes": 2000,
    }
    data.update(overrides)
    return data


def random_uuid() -> str:
    return str(uuid.uuid4())
