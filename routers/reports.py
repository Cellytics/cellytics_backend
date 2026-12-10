import csv
import io
import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from database import get_session
from models import Cell, CellReport, Fellowship, SeniorCell, User, Zone
from schemas import CellReportResponse, CellReportSubmit, PastorsRemarksUpdate, ReportAdminUpdate, ReportReview
from services.notification_service import notify_user
from services.report_pdf import render_report_pdf
from services.report_service import (
    FINANCE_FIELDS,
    PASTOR_ROLES,
    REVIEW_ROLES,
    ReportRuleError,
    ReportService,
    edits_remaining,
)
from utils.helpers import calculate_week_boundaries, local_today, utcnow
from utils.security import (
    ensure_cell_access,
    ensure_report_access,
    get_current_user,
    report_scope_filter,
    require_roles,
    require_system_admin,
)

logger = logging.getLogger(__name__)

router = APIRouter()

SUBMIT_ROLES = {"cell_leader", "senior_cell_leader", "fellowship_pastor", "zonal_admin", "system_admin"}
EXPORT_ROLES = {"senior_cell_leader", "fellowship_pastor", "zonal_pastor", "zonal_admin", "system_admin"}
STATUS_PATTERN = "^(draft|submitted|late|overdue)$"
REVIEW_PATTERN = "^(pending|approved|changes_requested)$"
MAX_EXPORT_ROWS = 20_000

Submitter = aliased(User)
Reviewer = aliased(User)


# ═══════════════════════════════════════════════════════════════════════════════
# QUERY + SERIALISATION HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _joined_report_query():
    return (
        select(CellReport, Cell, SeniorCell, Fellowship, Zone, Submitter, Reviewer)
        .join(Cell, CellReport.cell_id == Cell.id)
        .join(SeniorCell, Cell.senior_cell_id == SeniorCell.id)
        .join(Fellowship, SeniorCell.fellowship_id == Fellowship.id)
        .join(Zone, Fellowship.zone_id == Zone.id)
        .outerjoin(Submitter, CellReport.submitted_by_id == Submitter.id)
        .outerjoin(Reviewer, CellReport.reviewed_by_id == Reviewer.id)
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
    review_status: Optional[str] = None,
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
    if review_status:
        query = query.where(CellReport.review_status == review_status)
    if week_start:
        query = query.where(CellReport.week_start_date == week_start)
    if date_from:
        query = query.where(CellReport.meeting_date >= date_from)
    if date_to:
        query = query.where(CellReport.meeting_date <= date_to)
    return query


def _iso(value):
    return value.isoformat() if value else None


def serialize_report_summary(r: CellReport, cell: Cell, sc: SeniorCell, f: Fellowship,
                             zone: Zone, submitter: Optional[User] = None,
                             reviewer: Optional[User] = None) -> dict:
    return {
        "id": str(r.id),
        "cell_id": str(r.cell_id),
        "cell_name": cell.name,
        "cell_leader_name": (submitter.name if submitter else None) or cell.leader_name,
        "senior_cell_id": str(sc.id),
        "senior_cell_name": sc.name,
        "fellowship_id": str(f.id),
        "fellowship_name": f.name,
        "zone_id": str(zone.id),
        "zone_name": zone.name,
        "status": r.status,
        "review_status": r.review_status,
        "meeting_date": _iso(r.meeting_date),
        "submitted_at": _iso(r.submitted_at),
        "week_start_date": _iso(r.week_start_date),
        "total_attendance": r.total_attendance or 0,
        "first_timers": r.first_timers or 0,
        "filled_holy_ghost": r.filled_holy_ghost or 0,
        "new_members": r.new_members or 0,
        "number_saved": r.number_saved or 0,
        "souls_won": r.souls_won or 0,
        "currency": r.currency or "XAF",
        **{name: float(getattr(r, name) or 0) for name in FINANCE_FIELDS},
        "finance_total": float(r.finance_total or 0),
        "photo_count": len(r.photos or r.photo_urls or []),
        "edit_count": r.edit_count or 0,
        "edits_remaining": edits_remaining(r),
    }


def serialize_report_detail(r: CellReport, cell: Cell, sc: SeniorCell, f: Fellowship,
                            zone: Zone, submitter: Optional[User] = None,
                            reviewer: Optional[User] = None) -> dict:
    photos = r.photos or [{"url": u} for u in (r.photo_urls or [])]
    return {
        **serialize_report_summary(r, cell, sc, f, zone, submitter, reviewer),
        "submitted_by": str(r.submitted_by_id),
        "submitted_by_name": submitter.name if submitter else None,
        "week_end_date": _iso(r.week_end_date),
        "actual_meeting_day": r.actual_meeting_day,
        "submission_deadline": _iso(r.submission_deadline),
        "synced_from_offline": bool(r.synced_from_offline),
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
        "photo_urls": [p.get("url") for p in photos],
        "photos": photos,
        "review_remark": r.review_remark,
        "reviewed_by_name": reviewer.name if reviewer else None,
        "reviewed_at": _iso(r.reviewed_at),
        "client_id": r.client_id,
        "created_at": _iso(r.created_at),
        "updated_at": _iso(r.updated_at),
    }


async def _load_report_row(session: AsyncSession, report_id: UUID):
    result = await session.execute(_joined_report_query().where(CellReport.id == report_id))
    return result.first()


async def _load_accessible(session: AsyncSession, user: User, report_id: UUID):
    row = await _load_report_row(session, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    await ensure_report_access(session, user, report_id)
    return row


def _submit_response(report: CellReport, message: str) -> CellReportResponse:
    return CellReportResponse(
        id=str(report.id),
        cell_id=str(report.cell_id),
        status=report.status,
        submitted_at=report.submitted_at,
        submission_deadline=report.submission_deadline,
        message=message,
        edits_remaining=edits_remaining(report),
    )


def _duplicate_response(report_id) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": "A report for this cell and week has already been submitted.",
            "report_id": str(report_id),
        },
    )


async def _report_by_client_id(session: AsyncSession, client_id: Optional[str]):
    if not client_id:
        return None
    return await session.scalar(select(CellReport).where(CellReport.client_id == client_id))


# ═══════════════════════════════════════════════════════════════════════════════
# SUBMIT & EDIT
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/reports/submit", response_model=CellReportResponse)
async def submit_report(
    request: CellReportSubmit,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Submit a cell report for the week containing `meeting_date`.

    Sending the same `client_id` again returns the report already stored, so
    an offline outbox can safely retry. A different report for a week that
    already has one gets 409 (with `report_id`).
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

    retried = await _report_by_client_id(session, request.client_id)
    if retried and retried.cell_id == request.cell_id:
        return _submit_response(retried, "Report already received.")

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
    except ReportRuleError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except IntegrityError:
        # Lost a race with a concurrent submission for the same week
        await session.rollback()
        retried = await _report_by_client_id(session, request.client_id)
        if retried:
            return _submit_response(retried, "Report already received.")
        existing = await session.scalar(
            select(CellReport.id).where(
                CellReport.cell_id == request.cell_id, CellReport.week_start_date == week_start
            )
        )
        if existing:
            return _duplicate_response(existing)
        raise

    on_time = report.status == "submitted"
    return _submit_response(report, "Report submitted on time!" if on_time else "Report submitted late.")


@router.put("/reports/{report_id}", response_model=CellReportResponse)
async def edit_report(
    report_id: UUID,
    request: CellReportSubmit,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Correct a submitted report.

    Allowed twice, until the end of Saturday of the meeting week. When a
    pastor has asked for changes, one correction is allowed at any time.
    """
    require_roles(current_user, SUBMIT_ROLES)
    r, *_ = await _load_accessible(session, current_user, report_id)
    if request.cell_id != r.cell_id:
        raise HTTPException(status_code=422, detail="A report cannot be moved to another cell")

    try:
        ReportService.apply_edit(r, request, current_user.role)
    except ReportRuleError as e:
        raise HTTPException(status_code=409, detail=str(e))
    await session.commit()
    await session.refresh(r)
    return _submit_response(r, "Report updated.")


# ═══════════════════════════════════════════════════════════════════════════════
# REVIEW
# ═══════════════════════════════════════════════════════════════════════════════

async def _report_leader(session: AsyncSession, report: CellReport, cell: Cell) -> Optional[User]:
    """Who should hear about a review: the person who submitted, else the leader."""
    for user_id in (report.submitted_by_id, cell.leader_id):
        if user_id:
            user = await session.get(User, user_id)
            if user and user.is_active:
                return user
    return None


@router.post("/reports/{report_id}/review")
async def review_report(
    report_id: UUID,
    body: ReportReview,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Approve a report, or send it back to the leader with a remark.

    The leader is notified either way (in the app, and by push if enabled).
    """
    require_roles(current_user, REVIEW_ROLES, "Only pastors and senior cell leaders can review reports")
    r, cell, *_ = await _load_accessible(session, current_user, report_id)

    remark = (body.remark or "").strip() or None
    r.review_status = "approved" if body.action == "approve" else "changes_requested"
    r.review_remark = remark
    r.reviewed_by_id = current_user.id
    r.reviewed_at = utcnow()
    await session.commit()

    leader = await _report_leader(session, r, cell)
    pushed = False
    if leader and leader.id != current_user.id:
        week = f"{r.week_start_date:%d %b}"
        if body.action == "approve":
            text = f"Your report for the week of {week} was approved."
            if remark:
                text += f" {current_user.name}: {remark}"
            kind = "report_approved"
        else:
            text = (f"{current_user.name} asked you to correct your report for the week of "
                    f"{week}: {remark}")
            kind = "report_review"
        notification = await notify_user(
            session, leader, text, kind, title=cell.name, data={"report_id": str(r.id)}
        )
        pushed = notification.is_sent

    row = await _load_report_row(session, report_id)
    return {**serialize_report_detail(*row), "leader_notified": leader is not None, "pushed": pushed}


@router.patch("/reports/{report_id}")
async def correct_report(
    report_id: UUID,
    body: ReportAdminUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Correct any field of any report. System admin only.

    The leader's limits (two edits, until Saturday, not after approval) do not
    apply, and the correction does not use up the leader's edits. The meeting
    date must stay in the report's week, which is what the report belongs to.
    """
    require_system_admin(current_user)
    r = await session.get(CellReport, report_id)
    if not r:
        raise HTTPException(status_code=404, detail="Report not found")

    changes = body.model_dump(exclude_unset=True)
    if changes.get("meeting_date"):
        meeting_date = changes.pop("meeting_date")
        week_start, _, _ = calculate_week_boundaries(meeting_date)
        if week_start != r.week_start_date:
            raise HTTPException(status_code=409, detail="The meeting date must stay in the same week as the report.")
        r.meeting_date = meeting_date
        r.actual_meeting_day = meeting_date.strftime("%A").lower()
    changes.pop("meeting_date", None)

    review = changes.pop("review_status", None)
    text_fields = {"meeting_type", "finance_collected_by", "testimonies", "monthly_plans",
                   "challenges", "other_info", "pastors_remarks"}
    for name, value in changes.items():
        if name in text_fields:
            setattr(r, name, (value or "").strip() or None)
        elif value is not None:
            setattr(r, name, value)
    r.finance_total = sum((Decimal(str(getattr(r, f) or 0)) for f in FINANCE_FIELDS), Decimal("0"))

    if review and review != r.review_status:
        r.review_status = review
        if review == "pending":
            r.reviewed_by_id, r.reviewed_at = None, None
        else:
            r.reviewed_by_id, r.reviewed_at = current_user.id, utcnow()

    await session.commit()
    logger.info("Report corrected by system admin: report_id=%s fields=%s", r.id, sorted(body.model_fields_set))
    return serialize_report_detail(*await _load_report_row(session, report_id))


@router.delete("/reports/{report_id}")
async def delete_report(
    report_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete a report for good, e.g. a duplicate or a test. System admin only."""
    require_system_admin(current_user)
    r = await session.get(CellReport, report_id)
    if not r:
        raise HTTPException(status_code=404, detail="Report not found")
    await session.delete(r)
    await session.commit()
    logger.info("Report deleted by system admin: report_id=%s cell_id=%s week=%s",
                report_id, r.cell_id, r.week_start_date)
    return {"message": "Report deleted"}


@router.patch("/reports/{report_id}/pastors-remarks")
async def update_pastors_remarks(
    report_id: UUID,
    body: PastorsRemarksUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Add or edit the pastor's section of a report. Fellowship pastor and above."""
    require_roles(current_user, PASTOR_ROLES, "Only pastors can edit pastor's remarks")
    report, *_ = await _load_accessible(session, current_user, report_id)
    remarks = (body.pastors_remarks or "").strip()
    report.pastors_remarks = remarks or None
    await session.commit()
    return {"id": str(report.id), "pastors_remarks": report.pastors_remarks}


# ═══════════════════════════════════════════════════════════════════════════════
# READ & EXPORT
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/reports/export.csv")
async def export_reports_csv(
    cell_id: Optional[UUID] = None,
    senior_cell_id: Optional[UUID] = None,
    fellowship_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
    status: Optional[str] = Query(None, pattern=STATUS_PATTERN),
    review_status: Optional[str] = Query(None, pattern=REVIEW_PATTERN),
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
        zone_id, status, week_start, date_from, date_to, review_status,
    ).order_by(desc(CellReport.meeting_date), Fellowship.name, SeniorCell.name, Cell.name)
    rows = (await session.execute(query.limit(MAX_EXPORT_ROWS))).all()

    columns = [
        "meeting_date", "week_start_date", "fellowship_name", "senior_cell_name", "cell_name",
        "cell_leader_name", "status", "review_status", "submitted_at", "total_attendance",
        "first_timers", "new_members", "number_saved", "filled_holy_ghost", "souls_won",
        "currency", *FINANCE_FIELDS, "finance_total",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(serialize_report_summary(*row))

    filename = f"cell-reports-{date.today().isoformat()}.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/{report_id}/pdf")
async def report_pdf(
    report_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The report as a branded PDF, for printing or sharing."""
    row = await _load_accessible(session, current_user, report_id)
    detail = serialize_report_detail(*row)
    pdf = await render_report_pdf(session, detail)
    filename = f"cell-report-{detail['cell_name']}-{detail['meeting_date']}.pdf"
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in filename)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe}"'},
    )


@router.get("/reports/{report_id}")
async def get_report(
    report_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    row = await _load_accessible(session, current_user, report_id)
    return serialize_report_detail(*row)


@router.get("/reports")
async def list_reports(
    cell_id: Optional[UUID] = None,
    senior_cell_id: Optional[UUID] = None,
    fellowship_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
    status: Optional[str] = Query(None, pattern=STATUS_PATTERN),
    review_status: Optional[str] = Query(None, pattern=REVIEW_PATTERN),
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
        zone_id, status, week_start, date_from, date_to, review_status,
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
