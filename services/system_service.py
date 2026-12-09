"""The super admin's view of the whole system.

One read-only snapshot: is the platform healthy, are people using it, is
reporting happening, and what needs someone's attention. Everything comes
from existing tables; nothing here changes data.
"""

import asyncio
import time
from collections import defaultdict
from datetime import timedelta
from typing import Optional

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from models import Cell, CellReport, Fellowship, SeniorCell, StoredPhoto, User, Zone
from utils.helpers import as_aware, get_current_week, is_locked, utcnow

ROLES = ("cell_leader", "senior_cell_leader", "fellowship_pastor", "zonal_pastor", "zonal_admin", "system_admin")
ACTIVE_DAYS = 30
REVIEW_OVERDUE_DAYS = 3
LIST_LIMIT = 100
ACTIVITY_LIMIT = 40


async def _postgres_value(session: AsyncSession, sql: str) -> Optional[object]:
    """A single value from PostgreSQL-only SQL; None elsewhere (the tests use SQLite)."""
    if session.bind.dialect.name != "postgresql":
        return None
    async with session.begin_nested():  # a failure here must not undo the session
        try:
            return (await session.execute(text(sql))).scalar()
        except Exception:
            return None


async def _probe_r2() -> Optional[str]:
    """None when the R2 bucket answers, else a short reason."""
    from routers.uploads import _r2_client

    s = get_settings()
    client = _r2_client(s.r2_account_id, s.r2_access_key_id, s.r2_secret_access_key)
    try:
        await asyncio.wait_for(asyncio.to_thread(client.head_bucket, Bucket=s.r2_bucket), timeout=8)
        return None
    except asyncio.TimeoutError:
        return "no answer within 8 seconds"
    except Exception as exc:  # botocore errors carry a readable message
        return str(exc)[:200]


async def _health(session: AsyncSession) -> dict:
    s = get_settings()
    started = time.perf_counter()
    await session.execute(select(1))
    db_ms = round((time.perf_counter() - started) * 1000)

    if s.r2_configured:
        storage, storage_problem = "Cloudflare R2", await _probe_r2()
    elif s.appwrite_configured:
        storage, storage_problem = "Appwrite", None
    else:
        storage, storage_problem = "Database", None

    week_ago = utcnow() - timedelta(days=7)
    db_photos = (await session.execute(
        select(func.count(StoredPhoto.id), func.coalesce(func.sum(StoredPhoto.size_bytes), 0))
    )).one()
    recent_db_photos = (await session.execute(
        select(func.count(StoredPhoto.id)).where(StoredPhoto.created_at >= week_ago)
    )).scalar_one()

    return {
        "database_ms": db_ms,
        "database_bytes": await _postgres_value(session, "SELECT pg_database_size(current_database())"),
        "migration": await _postgres_value(session, "SELECT version_num FROM alembic_version"),
        "storage": storage,
        "storage_problem": storage_problem,
        "photos_in_database": db_photos[0],
        "photo_bytes_in_database": int(db_photos[1]),
        # With outside storage set up, new photos in the database are ones it refused.
        "photo_fallbacks_7d": recent_db_photos if storage != "Database" else 0,
        "push_configured": bool(s.firebase_credentials_json),
        "reminder_hour": s.reminder_hour if 0 <= s.reminder_hour <= 23 else None,
        "environment": s.environment,
    }


async def build_system_overview(session: AsyncSession) -> dict:
    now = utcnow()
    monday, _ = get_current_week()

    zones = {z.id: z for z in (await session.execute(select(Zone))).scalars()}
    fellowships = {f.id: f for f in (await session.execute(select(Fellowship))).scalars()}
    seniors = {s.id: s for s in (await session.execute(select(SeniorCell))).scalars()}
    cells = {c.id: c for c in (await session.execute(select(Cell).where(Cell.is_active.is_not(False)))).scalars()}
    users = list((await session.execute(select(User).where(User.is_active.is_not(False)))).scalars())

    def cell_fellowship(cell: Cell):
        sc = seniors.get(cell.senior_cell_id)
        return fellowships.get(sc.fellowship_id) if sc else None

    def unit_name(u: User) -> str:
        for unit_id, table in ((u.cell_id, cells), (u.senior_cell_id, seniors),
                               (u.fellowship_id, fellowships), (u.zone_id, zones)):
            if unit_id and unit_id in table:
                return table[unit_id].name
        return ""

    def person(u: User) -> dict:
        return {"id": str(u.id), "name": u.name, "role": u.role, "phone": u.phone,
                "unit": unit_name(u), "last_login": u.last_login}

    # ── Adoption ─────────────────────────────────────────────────────────────
    active_since = now - timedelta(days=ACTIVE_DAYS)
    by_role = {r: {"total": 0, "signed_in": 0, "active_30d": 0, "one_time_pin": 0, "locked": 0} for r in ROLES}
    for u in users:
        row = by_role.setdefault(u.role, {"total": 0, "signed_in": 0, "active_30d": 0, "one_time_pin": 0, "locked": 0})
        row["total"] += 1
        row["signed_in"] += bool(u.last_login)
        row["active_30d"] += bool(u.last_login and as_aware(u.last_login) >= active_since)
        row["one_time_pin"] += bool(u.must_change_pin)
        row["locked"] += is_locked(u.locked_until)
    adoption = [{"role": r, **v} for r, v in by_role.items() if v["total"]]

    # ── This week's reporting, per fellowship ────────────────────────────────
    week_reports = list((await session.execute(
        select(CellReport).where(CellReport.week_start_date == monday)
    )).scalars())
    reported_cells = {r.cell_id for r in week_reports}
    leaders_by_cell = {u.cell_id: u for u in users if u.role == "cell_leader" and u.cell_id}

    rows = defaultdict(lambda: {"cells": 0, "reported": 0, "late": 0, "awaiting_review": 0,
                                "sent_back": 0, "leaders": 0, "leaders_signed_in": 0})
    for cell in cells.values():
        f = cell_fellowship(cell)
        if not f:
            continue
        row = rows[f.id]
        row["cells"] += 1
        row["reported"] += cell.id in reported_cells
        leader = leaders_by_cell.get(cell.id)
        if leader:
            row["leaders"] += 1
            row["leaders_signed_in"] += bool(leader.last_login)
    for r in week_reports:
        cell = cells.get(r.cell_id)
        f = cell_fellowship(cell) if cell else None
        if not f:
            continue
        row = rows[f.id]
        row["late"] += r.status == "late"
        row["awaiting_review"] += r.review_status == "pending"
        row["sent_back"] += r.review_status == "changes_requested"

    pulse = sorted(
        ({"fellowship_id": str(fid), "fellowship": fellowships[fid].name,
          "zone": zones[fellowships[fid].zone_id].name if fellowships[fid].zone_id in zones else "", **v}
         for fid, v in rows.items()),
        key=lambda x: (x["zone"], x["fellowship"]),
    )
    totals = {k: sum(p[k] for p in pulse) for k in ("cells", "reported", "late", "awaiting_review", "sent_back")}
    totals["offline_synced"] = sum(1 for r in week_reports if r.synced_from_offline)

    # ── Needs attention ──────────────────────────────────────────────────────
    never_signed_in = sorted((u for u in users if not u.last_login and u.role != "system_admin"),
                             key=lambda u: (ROLES.index(u.role) if u.role in ROLES else 9, u.name))
    locked = [u for u in users if is_locked(u.locked_until)]

    # A unit is led when it names its leader, or an active user of the right
    # role belongs to it (older records only link from the user's side).
    led_fellowships = {u.fellowship_id for u in users if u.role == "fellowship_pastor"}
    led_seniors = {u.senior_cell_id for u in users if u.role == "senior_cell_leader"}
    led_cells = {u.cell_id for u in users if u.role == "cell_leader"}
    unled = (
        [{"type": "fellowship", "id": str(f.id), "name": f.name, "parent": zones[f.zone_id].name if f.zone_id in zones else ""}
         for f in fellowships.values() if not f.pastor_id and f.id not in led_fellowships]
        + [{"type": "senior_cell", "id": str(s.id), "name": s.name,
            "parent": fellowships[s.fellowship_id].name if s.fellowship_id in fellowships else ""}
           for s in seniors.values() if not s.leader_id and s.id not in led_seniors]
        + [{"type": "cell", "id": str(c.id), "name": c.name,
            "parent": seniors[c.senior_cell_id].name if c.senior_cell_id in seniors else ""}
           for c in cells.values() if not c.leader_id and c.id not in led_cells]
    )

    overdue_before = now - timedelta(days=REVIEW_OVERDUE_DAYS)
    overdue = list((await session.execute(
        select(CellReport)
        .where(CellReport.review_status == "pending", CellReport.submitted_at < overdue_before)
        .order_by(CellReport.submitted_at)
        .limit(LIST_LIMIT)
    )).scalars())

    def report_ref(r: CellReport) -> dict:
        cell = cells.get(r.cell_id)
        f = cell_fellowship(cell) if cell else None
        return {"id": str(r.id), "cell": cell.name if cell else "", "fellowship": f.name if f else "",
                "meeting_date": r.meeting_date, "submitted_at": r.submitted_at}

    # ── Recent activity ──────────────────────────────────────────────────────
    users_by_id = {u.id: u for u in users}
    events = [{"type": "sign_in", "at": u.last_login, "who": u.name, "role": u.role, "detail": unit_name(u)}
              for u in sorted((u for u in users if u.last_login), key=lambda u: u.last_login, reverse=True)[:ACTIVITY_LIMIT]]
    recent = list((await session.execute(
        select(CellReport).where(CellReport.submitted_at.is_not(None))
        .order_by(CellReport.submitted_at.desc()).limit(ACTIVITY_LIMIT)
    )).scalars())
    reviewed = list((await session.execute(
        select(CellReport).where(CellReport.reviewed_at.is_not(None))
        .order_by(CellReport.reviewed_at.desc()).limit(ACTIVITY_LIMIT)
    )).scalars())
    for r in recent:
        by = users_by_id.get(r.submitted_by_id)
        events.append({"type": "report", "at": r.submitted_at, "who": by.name if by else "",
                       "role": by.role if by else "", "detail": report_ref(r)["cell"], "report_id": str(r.id)})
    for r in reviewed:
        by = users_by_id.get(r.reviewed_by_id)
        events.append({"type": "approved" if r.review_status == "approved" else "sent_back", "at": r.reviewed_at,
                       "who": by.name if by else "", "role": by.role if by else "",
                       "detail": report_ref(r)["cell"], "report_id": str(r.id)})
    events.sort(key=lambda e: as_aware(e["at"]), reverse=True)

    return {
        "generated_at": now,
        "week_start": monday,
        "health": await _health(session),
        "counts": {"zones": len(zones), "fellowships": len(fellowships), "senior_cells": len(seniors),
                   "cells": len(cells), "users": len(users)},
        "adoption": adoption,
        "pulse": pulse,
        "pulse_totals": totals,
        "attention": {
            "never_signed_in": [person(u) for u in never_signed_in[:LIST_LIMIT]],
            "never_signed_in_total": len(never_signed_in),
            "locked": [person(u) | {"locked_until": u.locked_until} for u in locked],
            "units_without_leader": unled[:LIST_LIMIT],
            "units_without_leader_total": len(unled),
            "overdue_reviews": [report_ref(r) for r in overdue],
        },
        "activity": events[:ACTIVITY_LIMIT],
    }
