from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from models import CellReport
from schemas import CellReportSubmit
from utils.helpers import REPORT_TZ, as_aware, calculate_week_boundaries, utcnow

FINANCE_FIELDS = (
    "finance_offerings",
    "finance_tithes",
    "finance_thanksgiving",
    "finance_seed",
    "finance_partnership",
    "finance_first_fruits",
)

# Roles allowed to write the pastor's section of a report (FR spec: the
# pastor's remarks must not be editable by cell leaders).
PASTOR_ROLES = {"fellowship_pastor", "zonal_pastor", "zonal_admin", "system_admin"}

# Roles that may approve a report or send it back for changes. Senior cell
# leaders oversee their cells' reports, so they review too.
REVIEW_ROLES = PASTOR_ROLES | {"senior_cell_leader"}

# A submitted report can be corrected this many times, until the deadline.
MAX_EDITS = 2

# Photos must be taken in the meeting week. One day of slack either side
# covers phones whose clock or timezone is slightly off.
PHOTO_SLACK = timedelta(days=1)

CENTS = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENTS, rounding=ROUND_HALF_UP)


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


class ReportRuleError(ValueError):
    """A report change that the reporting rules don't allow. The message is
    shown to the user."""


def edit_window_open(report: CellReport, now: Optional[datetime] = None) -> bool:
    return (now or utcnow()) < as_aware(report.submission_deadline)


def edits_remaining(report: CellReport, now: Optional[datetime] = None) -> int:
    """How many more times the leader may change this report."""
    if report.review_status == "changes_requested":
        # A pastor asked for changes: one correction is always allowed.
        return max(1, MAX_EDITS - (report.edit_count or 0))
    if report.review_status == "approved" or not edit_window_open(report, now):
        return 0
    return max(0, MAX_EDITS - (report.edit_count or 0))


def check_photo_dates(photos: list, meeting_date: date) -> None:
    """Reject photos whose capture time falls outside the meeting week."""
    week_start, week_end, _ = calculate_week_boundaries(meeting_date)
    earliest = datetime.combine(week_start, datetime.min.time(), tzinfo=REPORT_TZ) - PHOTO_SLACK
    latest = datetime.combine(week_end + timedelta(days=1), datetime.min.time(),
                              tzinfo=REPORT_TZ) + PHOTO_SLACK
    for photo in photos:
        taken = photo.get("taken_at")
        if not taken:
            continue
        taken_at = as_aware(datetime.fromisoformat(str(taken).replace("Z", "+00:00")))
        if not earliest <= taken_at < latest:
            raise ReportRuleError(
                f"A photo was taken on {taken_at.astimezone(REPORT_TZ):%d %b %Y}, outside the "
                f"meeting week ({week_start:%d %b} - {week_end:%d %b}). "
                "Use photos from this week's meeting."
            )


def _fields_from_request(request: CellReportSubmit, user_role: str) -> dict:
    """Column values taken from a submission (shared by create and edit)."""
    finances = {f: money(getattr(request, f)) for f in FINANCE_FIELDS}
    # Oblation from older app builds is offerings under another name.
    finances["finance_offerings"] += money(request.finance_oblation)
    photos = request.photo_entries()
    check_photo_dates(photos, request.meeting_date)

    fields = dict(
        meeting_date=request.meeting_date,
        actual_meeting_day=_clean(request.actual_meeting_day)
        or request.meeting_date.strftime("%A").lower(),
        meeting_week=_clean(request.meeting_week),
        meeting_type=_clean(request.meeting_type),
        meeting_duration=request.meeting_duration,
        bible_class_teachers=[t.strip() for t in request.bible_class_teachers if t and t.strip()],
        activities=[a.model_dump() for a in request.activities],
        first_timers=request.first_timers,
        number_saved=request.number_saved,
        filled_holy_ghost=request.filled_holy_ghost,
        total_attendance=request.total_attendance,
        new_members=request.new_members,
        souls_retained=request.souls_retained,
        souls_won=request.souls_won,
        souls_on_tracker=request.souls_on_tracker,
        currency=request.currency,
        **finances,
        finance_total=sum(finances.values(), Decimal("0")),
        finance_collected_by=_clean(request.finance_collected_by),
        testimonies=_clean(request.testimonies),
        monthly_plans=_clean(request.monthly_plans),
        challenges=_clean(request.challenges),
        soul_winning_records=[r.model_dump(mode="json") for r in request.soul_winning_records],
        other_info=_clean(request.other_info),
        photos=photos,
        photo_urls=[p["url"] for p in photos],
    )
    if user_role in PASTOR_ROLES:
        fields["pastors_remarks"] = _clean(request.pastors_remarks)
    return fields


class ReportService:
    @staticmethod
    def build_report(request: CellReportSubmit, user_id: UUID, user_role: str) -> CellReport:
        """Build (but don't save) a CellReport from a submission."""
        week_start, week_end, deadline = calculate_week_boundaries(request.meeting_date)
        now = utcnow()
        return CellReport(
            cell_id=request.cell_id,
            submitted_by_id=user_id,
            week_start_date=week_start,
            week_end_date=week_end,
            submission_deadline=deadline,
            status="submitted" if now <= deadline else "late",
            submitted_at=now,
            synced_from_offline=request.synced_from_offline,
            client_id=request.client_id,
            edit_count=0,
            review_status="pending",
            **_fields_from_request(request, user_role),
        )

    @staticmethod
    async def create_report(
        session: AsyncSession, request: CellReportSubmit, user_id: UUID, user_role: str
    ) -> CellReport:
        report = ReportService.build_report(request, user_id, user_role)
        session.add(report)
        await session.commit()
        await session.refresh(report)
        return report

    @staticmethod
    def apply_edit(report: CellReport, request: CellReportSubmit, user_role: str) -> None:
        """Apply a leader's correction to a submitted report.

        Raises ReportRuleError if the report can no longer be changed. The
        week cannot change: a report belongs to the week it was filed for.
        """
        if edits_remaining(report) <= 0:
            if report.review_status == "approved":
                raise ReportRuleError("This report has been approved and can no longer be changed.")
            if not edit_window_open(report):
                raise ReportRuleError("Reports can only be corrected until the end of Saturday.")
            raise ReportRuleError(f"This report has already been corrected {MAX_EDITS} times.")

        week_start, _, _ = calculate_week_boundaries(request.meeting_date)
        if week_start != report.week_start_date:
            raise ReportRuleError("The meeting date must stay in the same week as the original report.")

        for name, value in _fields_from_request(request, user_role).items():
            setattr(report, name, value)
        report.edit_count = (report.edit_count or 0) + 1
        if report.review_status == "changes_requested":
            report.review_status = "pending"
