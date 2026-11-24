import csv
import io
import logging
from datetime import date, timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from models import Cell, CellReport, Fellowship, SeniorCell, User
from schemas import CellReportResponse, CellReportSubmit, PastorsRemarksUpdate
from services.report_service import FINANCE_FIELDS, PASTOR_ROLES, ReportService
from utils.helpers import calculate_week_boundaries, local_today
from utils.security import (
    ensure_cell_access,
    ensure_report_access,
    get_current_user,
    report_scope_filter,
    require_roles,
)

logger = logging.getLogger(__name__)

router = APIRouter()

SUBMIT_ROLES = {"cell_leader", "senior_cell_leader", "fellowship_pastor", "zonal_admin", "system_admin"}
EXPORT_ROLES = {"senior_cell_leader", "fellowship_pastor", "zonal_pastor", "zonal_admin", "system_admin"}
STATUS_PATTERN = "^(draft|submitted|late|overdue)$"
MAX_EXPORT_ROWS = 20_000


# ═══════════════════════════════════════════════════════════════════════════════
# QUERY + SERIALISATION HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _joined_report_query():
    return (
        select(CellReport, Cell, SeniorCell, Fellowship)
        .join(Cell, CellReport.cell_id == Cell.id)
        .join(SeniorCell, Cell.senior_cell_id == SeniorCell.id)
        .join(Fellowship, SeniorCell.fellowship_id == Fellowship.id)
    )


def _apply_filters(
    query,
    user: User,
    cell_id: Optional[UUID] = None,
    senior_cell_id: Optional[UUID] = None,
    fellowship_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
    status: Optional[str] = None,
    week_start: Optional[date] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    scope = report_scope_filter(user)
    if scope is not None:
        query = query.where(scope)
    if cell_id:
        query = query.where(CellReport.cell_id == cell_id)
    if senior_cell_id:
        query = query.where(Cell.senior_cell_id == senior_cell_id)
    if fellowship_id:
        query = query.where(SeniorCell.fellowship_id == fellowship_id)
    if zone_id:
        query = query.where(Fellowship.zone_id == zone_id)
    if status:
        query = query.where(CellReport.status == status)
    if week_start:
        query = query.where(CellReport.week_start_date == week_start)
    if date_from:
        query = query.where(CellReport.meeting_date >= date_from)
    if date_to:
        query = query.where(CellReport.meeting_date <= date_to)
    return query


def _iso(value):
    return value.isoformat() if value else None


def serialize_report_summary(r: CellReport, cell: Cell, sc: SeniorCell, f: Fellowship) -> dict:
    return {
        "id": str(r.id),
        "cell_id": str(r.cell_id),
        "cell_name": cell.name,
        "senior_cell_id": str(sc.id),
        "senior_cell_name": sc.name,
        "fellowship_id": str(f.id),
        "fellowship_name": f.name,
        "status": r.status,
        "meeting_date": _iso(r.meeting_date),
        "submitted_at": _iso(r.submitted_at),
        "week_start_date": _iso(r.week_start_date),
        "total_attendance": r.total_attendance or 0,
        "first_timers": r.first_timers or 0,
        "filled_holy_ghost": r.filled_holy_ghost or 0,
        "new_members": r.new_members or 0,
        "number_saved": r.number_saved or 0,
        "souls_won": r.souls_won or 0,
        **{name: float(getattr(r, name) or 0) for name in FINANCE_FIELDS},
        "finance_total": float(r.finance_total or 0),
    }


def serialize_report_detail(r: CellReport, cell: Cell, sc: SeniorCell, f: Fellowship) -> dict:
    return {
        **serialize_report_summary(r, cell, sc, f),
        "submitted_by": str(r.submitted_by_id),
        "week_end_date": _iso(r.week_end_date),
        "actual_meeting_day": r.actual_meeting_day,
        "submission_deadline": _iso(r.submission_deadline),
        "meeting_week": r.meeting_week,
        "meeting_type": r.meeting_type,
        "meeting_duration": r.meeting_duration,
        "bible_class_teachers": r.bible_class_teachers or [],
        "activities": r.activities or [],
        "souls_retained": r.souls_retained or 0,
        "souls_on_tracker": r.souls_on_tracker or 0,
        "finance_collected_by": r.finance_collected_by,
        "testimonies": r.testimonies,
        "monthly_plans": r.monthly_plans,
        "challenges": r.challenges,
        "soul_winning_records": r.soul_winning_records or [],
        "pastors_remarks": r.pastors_remarks,
        "other_info": r.other_info,
        "photo_urls": r.photo_urls or [],
        "created_at": _iso(r.created_at),
        "updated_at": _iso(r.updated_at),
    }


async def _load_report_row(session: AsyncSession, report_id: UUID):
    result = await session.execute(_joined_report_query().where(CellReport.id == report_id))
    return result.first()


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/reports/submit", response_model=CellReportResponse)
async def submit_report(
    request: CellReportSubmit,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Submit a cell report for the week containing `meeting_date`.

    Returns 409 (with `report_id`) if this cell already has a report for that
    week, so an offline client retrying a submission can mark it as synced.
    """
    require_roles(current_user, SUBMIT_ROLES)

    cell = await session.get(Cell, request.cell_id)
    if not cell:
        raise HTTPException(status_code=404, detail="Cell not found")
    await ensure_cell_access(session, current_user, request.cell_id)
    if cell.is_active is False:
        raise HTTPException(status_code=400, detail="This cell is no longer active")

    # One day of slack for devices whose clock or timezone is ahead.
    if request.meeting_date > local_today() + timedelta(days=1):
        raise HTTPException(status_code=422, detail="Meeting date cannot be in the future")

    week_start, _, _ = calculate_week_boundaries(request.meeting_date)
    existing = await session.scalar(
        select(CellReport.id).where(
            CellReport.cell_id == request.cell_id, CellReport.week_start_date == week_start
        )
    )
    if existing:
        return _duplicate_response(existing)

    try:
        report = await ReportService.create_report(
            session, request, current_user.id, current_user.role
        )
    except IntegrityError:
        # Lost a race with a concurrent submission for the same week
        await session.rollback()
        existing = await session.scalar(
            select(CellReport.id).where(
                CellReport.cell_id == request.cell_id, CellReport.week_start_date == week_start
            )
        )
        if existing:
            return _duplicate_response(existing)
        raise

    on_time = report.status == "submitted"
    return CellReportResponse(
        id=str(report.id),
        cell_id=str(report.cell_id),
        status=report.status,
        submitted_at=report.submitted_at,
        submission_deadline=report.submission_deadline,
        message="Report submitted on time!" if on_time else "Report submitted late.",
    )


def _duplicate_response(report_id) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": "A report for this cell and week has already been submitted.",
            "report_id": str(report_id),
        },
    )


@router.get("/reports/export.csv")
async def export_reports_csv(
    cell_id: Optional[UUID] = None,
    senior_cell_id: Optional[UUID] = None,
    fellowship_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
    status: Optional[str] = Query(None, pattern=STATUS_PATTERN),
    week_start: Optional[date] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Export reports in the caller's scope as CSV (FR-3.3, FR-3.4)."""
    require_roles(current_user, EXPORT_ROLES)
    query = _apply_filters(
        _joined_report_query(), current_user, cell_id, senior_cell_id, fellowship_id,
        zone_id, status, week_start, date_from, date_to,
    ).order_by(desc(CellReport.meeting_date), Fellowship.name, SeniorCell.name, Cell.name)
    rows = (await session.execute(query.limit(MAX_EXPORT_ROWS))).all()

    columns = [
        "meeting_date", "week_start_date", "fellowship_name", "senior_cell_name", "cell_name",
        "status", "submitted_at", "total_attendance", "first_timers", "new_members",
        "number_saved", "filled_holy_ghost", "souls_won", *FINANCE_FIELDS, "finance_total",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for r, cell, sc, f in rows:
        writer.writerow(serialize_report_summary(r, cell, sc, f))

    filename = f"cell-reports-{date.today().isoformat()}.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/{report_id}")
async def get_report(
    report_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    row = await _load_report_row(session, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    await ensure_report_access(session, current_user, report_id)
    return serialize_report_detail(*row)


@router.patch("/reports/{report_id}/pastors-remarks")
async def update_pastors_remarks(
    report_id: UUID,
    body: PastorsRemarksUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Add or edit the pastor's section of a report. Fellowship pastor and above."""
    require_roles(current_user, PASTOR_ROLES, "Only pastors can edit pastor's remarks")
    row = await _load_report_row(session, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    await ensure_report_access(session, current_user, report_id)

    report = row[0]
    remarks = (body.pastors_remarks or "").strip()
    report.pastors_remarks = remarks or None
    await session.commit()
    return {"id": str(report.id), "pastors_remarks": report.pastors_remarks}


@router.get("/reports")
async def list_reports(
    cell_id: Optional[UUID] = None,
    senior_cell_id: Optional[UUID] = None,
    fellowship_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
    status: Optional[str] = Query(None, pattern=STATUS_PATTERN),
    week_start: Optional[date] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """List reports in the caller's scope, newest first."""
    if cell_id:
        await ensure_cell_access(session, current_user, cell_id)

    query = _apply_filters(
        _joined_report_query(), current_user, cell_id, senior_cell_id, fellowship_id,
        zone_id, status, week_start, date_from, date_to,
    )
    query = (
        query.order_by(desc(CellReport.meeting_date), desc(CellReport.submitted_at))
        .offset(offset)
        .limit(limit)
    )
    rows = (await session.execute(query)).all()
    return {
        "count": len(rows),
        "offset": offset,
        "limit": limit,
        "reports": [serialize_report_summary(*row) for row in rows],
    }
