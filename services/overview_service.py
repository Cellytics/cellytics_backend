"""Dashboard numbers for any level of the organisation, from real reports.

One builder serves the zone, fellowship and senior cell dashboards: it takes
the cells in scope, groups them (fellowships, senior cells or cells), and
returns totals for a period, a weekly trend, this week's submission picture
and the review queue.
"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import Cell, CellReport, Fellowship, SeniorCell, User
from utils.helpers import local_today, week_start_for

TREND_WEEKS = 12
PERIODS = ("week", "month", "year")


def period_bounds(period: str, today: Optional[date] = None) -> Tuple[date, date]:
    """First and last Monday (week starts) included in the period."""
    today = today or local_today()
    this_week = week_start_for(today)
    if period == "month":
        start = week_start_for(today.replace(day=1))
        if start.month != today.month:  # the month's first Monday-week
            start += timedelta(days=7)
        return min(start, this_week), this_week
    if period == "year":
        start = week_start_for(date(today.year, 1, 1))
        if start.year != today.year:
            start += timedelta(days=7)
        return min(start, this_week), this_week
    return this_week, this_week


def _weeks_between(first: date, last: date) -> int:
    return (last - first).days // 7 + 1


def _totals(reports: List[CellReport]) -> dict:
    by_currency: Counter = Counter()
    for r in reports:
        by_currency[r.currency or "XAF"] += float(r.finance_total or 0)
    currency = by_currency.most_common(1)[0][0] if by_currency else "XAF"
    return {
        "reports": len(reports),
        "attendance": sum(r.total_attendance or 0 for r in reports),
        "first_timers": sum(r.first_timers or 0 for r in reports),
        "new_members": sum(r.new_members or 0 for r in reports),
        "souls_won": sum(r.souls_won or 0 for r in reports),
        "filled_holy_ghost": sum(r.filled_holy_ghost or 0 for r in reports),
        "giving": round(by_currency.get(currency, 0.0), 2),
        "currency": currency,
        # Present only when reports were filed in more than one currency
        "giving_other_currencies": {
            c: round(v, 2) for c, v in by_currency.items() if c != currency
        },
    }


def _rate(reported: int, expected: int) -> float:
    return round(reported / expected * 100, 1) if expected else 0.0


async def build_overview(
    session: AsyncSession,
    cells: List[Cell],
    groups: Dict[UUID, dict],
    group_of: Dict[UUID, UUID],
    period: str = "week",
) -> dict:
    """Numbers for `cells`, with a breakdown by group.

    `groups` maps a group id to {"name", "leader_name"?}; `group_of` maps each
    cell id to its group id.
    """
    period = period if period in PERIODS else "week"
    today = local_today()
    this_week = week_start_for(today)
    first, last = period_bounds(period, today)
    trend_start = this_week - timedelta(weeks=TREND_WEEKS - 1)
    since = min(first, trend_start)

    cell_ids = [c.id for c in cells]
    reports: List[CellReport] = []
    if cell_ids:
        reports = list((await session.execute(
            select(CellReport).where(
                CellReport.cell_id.in_(cell_ids),
                CellReport.week_start_date >= since,
                CellReport.week_start_date <= this_week,
            )
        )).scalars())

    in_period = [r for r in reports if first <= r.week_start_date <= last]
    weeks = _weeks_between(first, last)
    expected = len(cells) * weeks

    # ── This week ────────────────────────────────────────────────────────────
    this_weeks = {r.cell_id: r for r in reports if r.week_start_date == this_week}
    missing = [
        {"cell_id": str(c.id), "cell_name": c.name, "leader_name": c.leader_name,
         "group_name": groups.get(group_of.get(c.id), {}).get("name")}
        for c in sorted(cells, key=lambda c: c.name) if c.id not in this_weeks
    ]
    submission = {
        "week_start": this_week.isoformat(),
        "on_time": sum(1 for r in this_weeks.values() if r.status == "submitted"),
        "late": sum(1 for r in this_weeks.values() if r.status == "late"),
        "missing": len(missing),
        "missing_cells": missing,
    }

    # ── Weekly trend ─────────────────────────────────────────────────────────
    by_week = defaultdict(list)
    for r in reports:
        if r.week_start_date >= trend_start:
            by_week[r.week_start_date].append(r)
    trend = []
    for i in range(TREND_WEEKS):
        week = trend_start + timedelta(weeks=i)
        t = _totals(by_week.get(week, []))
        trend.append({
            "week_start": week.isoformat(),
            "reports": t["reports"],
            "attendance": t["attendance"],
            "first_timers": t["first_timers"],
            "souls_won": t["souls_won"],
            "giving": t["giving"],
            "submission_rate": _rate(t["reports"], len(cells)),
        })

    # ── Breakdown by group ───────────────────────────────────────────────────
    cells_per_group = Counter(group_of.get(c.id) for c in cells)
    reports_per_group = defaultdict(list)
    for r in in_period:
        reports_per_group[group_of.get(r.cell_id)].append(r)
    breakdown = []
    for group_id, info in groups.items():
        g_reports = reports_per_group.get(group_id, [])
        t = _totals(g_reports)
        g_cells = cells_per_group.get(group_id, 0)
        breakdown.append({
            "id": str(group_id),
            "name": info.get("name"),
            "leader_name": info.get("leader_name"),
            "cells": g_cells,
            "reports": t["reports"],
            "submission_rate": _rate(t["reports"], g_cells * weeks),
            "reported_this_week": sum(
                1 for c in cells if group_of.get(c.id) == group_id and c.id in this_weeks
            ),
            "attendance": t["attendance"],
            "first_timers": t["first_timers"],
            "souls_won": t["souls_won"],
            "giving": t["giving"],
            "currency": t["currency"],
            "pending_review": sum(1 for r in g_reports if r.review_status == "pending"),
        })
    breakdown.sort(key=lambda g: (g["name"] or "").lower())

    top = _top_of_week(reports, cells, groups, group_of, this_week)

    # ── Review queue (all time, so nothing is forgotten) ─────────────────────
    review = Counter()
    if cell_ids:
        rows = await session.execute(
            select(CellReport.review_status).where(CellReport.cell_id.in_(cell_ids))
        )
        review = Counter(rows.scalars())

    totals = _totals(in_period)
    return {
        "period": period,
        "period_start": first.isoformat(),
        "period_end": (last + timedelta(days=6)).isoformat(),
        "weeks_in_period": weeks,
        "totals": {
            **totals,
            "cells": len(cells),
            "groups": len(groups),
            "submission_rate": _rate(len(in_period), expected),
            "on_time": sum(1 for r in in_period if r.status == "submitted"),
            "late": sum(1 for r in in_period if r.status == "late"),
        },
        "this_week": submission,
        "trend": trend,
        "breakdown": breakdown,
        "top_of_week": top,
        "review": {
            "pending": review.get("pending", 0),
            "approved": review.get("approved", 0),
            "changes_requested": review.get("changes_requested", 0),
        },
    }


def _top_of_week(
    reports: List[CellReport],
    cells: List[Cell],
    groups: Dict[UUID, dict],
    group_of: Dict[UUID, UUID],
    this_week: date,
) -> Optional[dict]:
    """The group that did best in the latest week with reports in.

    This week once any report is in, otherwise last week, so Monday's
    dashboard still celebrates someone. Ranked by share of cells reporting,
    then souls won, then attendance, then first timers.
    """
    week = this_week
    week_reports = [r for r in reports if r.week_start_date == week]
    if not week_reports:
        week = this_week - timedelta(weeks=1)
        week_reports = [r for r in reports if r.week_start_date == week]
    if not week_reports:
        return None

    cells_per_group = Counter(group_of.get(c.id) for c in cells)
    per_group = defaultdict(list)
    for r in week_reports:
        per_group[group_of.get(r.cell_id)].append(r)

    ranked = []
    for group_id, g_reports in per_group.items():
        if group_id not in groups:
            continue
        t = _totals(g_reports)
        rate = _rate(len(g_reports), cells_per_group.get(group_id, 0) or len(g_reports))
        ranked.append(((rate, t["souls_won"], t["attendance"], t["first_timers"]), group_id, t, rate))
    if not ranked:
        return None
    ranked.sort(key=lambda x: x[0], reverse=True)
    _, group_id, t, rate = ranked[0]
    info = groups[group_id]
    return {
        "id": str(group_id),
        "name": info.get("name"),
        "leader_name": info.get("leader_name"),
        "week_start": week.isoformat(),
        "is_this_week": week == this_week,
        "cells": cells_per_group.get(group_id, 0),
        "reports": t["reports"],
        "submission_rate": min(rate, 100.0),
        "attendance": t["attendance"],
        "first_timers": t["first_timers"],
        "souls_won": t["souls_won"],
        "giving": t["giving"],
        "currency": t["currency"],
    }


async def _leader_names(session: AsyncSession, ids) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = await session.execute(select(User.id, User.name).where(User.id.in_(ids)))
    return dict(rows.all())


async def zone_overview(session: AsyncSession, zone_id: UUID, period: str) -> dict:
    fellowships = (await session.execute(
        select(Fellowship).where(Fellowship.zone_id == zone_id)
    )).scalars().all()
    pastors = await _leader_names(session, (f.pastor_id for f in fellowships))
    rows = (await session.execute(
        select(Cell, SeniorCell.fellowship_id)
        .join(SeniorCell, Cell.senior_cell_id == SeniorCell.id)
        .join(Fellowship, SeniorCell.fellowship_id == Fellowship.id)
        .where(Fellowship.zone_id == zone_id, Cell.is_active.isnot(False))
    )).all()
    groups = {f.id: {"name": f.name, "leader_name": pastors.get(f.pastor_id)} for f in fellowships}
    return await build_overview(session, [c for c, _ in rows], groups,
                                {c.id: fid for c, fid in rows}, period)


async def fellowship_overview(session: AsyncSession, fellowship_id: UUID, period: str) -> dict:
    senior_cells = (await session.execute(
        select(SeniorCell).where(SeniorCell.fellowship_id == fellowship_id)
    )).scalars().all()
    leaders = await _leader_names(session, (sc.leader_id for sc in senior_cells))
    cells = (await session.execute(
        select(Cell).where(Cell.senior_cell_id.in_([sc.id for sc in senior_cells]),
                           Cell.is_active.isnot(False))
    )).scalars().all() if senior_cells else []
    groups = {sc.id: {"name": sc.name, "leader_name": leaders.get(sc.leader_id) or sc.leader_name}
              for sc in senior_cells}
    return await build_overview(session, list(cells), groups,
                                {c.id: c.senior_cell_id for c in cells}, period)


async def senior_cell_overview(session: AsyncSession, senior_cell_id: UUID, period: str) -> dict:
    cells = (await session.execute(
        select(Cell).where(Cell.senior_cell_id == senior_cell_id, Cell.is_active.isnot(False))
    )).scalars().all()
    leaders = await _leader_names(session, (c.leader_id for c in cells))
    groups = {c.id: {"name": c.name, "leader_name": leaders.get(c.leader_id) or c.leader_name}
              for c in cells}
    return await build_overview(session, list(cells), groups, {c.id: c.id for c in cells}, period)
