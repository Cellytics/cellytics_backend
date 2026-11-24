from decimal import ROUND_HALF_UP, Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from models import CellReport
from schemas import CellReportSubmit
from utils.helpers import calculate_week_boundaries, utcnow

FINANCE_FIELDS = (
    "finance_oblation",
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

CENTS = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENTS, rounding=ROUND_HALF_UP)


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


class ReportService:
    @staticmethod
    def build_report(request: CellReportSubmit, user_id: UUID, user_role: str) -> CellReport:
        """Build (but don't save) a CellReport from a submission."""
        week_start, week_end, deadline = calculate_week_boundaries(request.meeting_date)
        now = utcnow()
        finances = {f: money(getattr(request, f)) for f in FINANCE_FIELDS}

        return CellReport(
            cell_id=request.cell_id,
            submitted_by_id=user_id,
            meeting_date=request.meeting_date,
            week_start_date=week_start,
            week_end_date=week_end,
            actual_meeting_day=_clean(request.actual_meeting_day)
            or request.meeting_date.strftime("%A").lower(),
            submission_deadline=deadline,
            status="submitted" if now <= deadline else "late",
            submitted_at=now,
            synced_from_offline=False,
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
            **finances,
            finance_total=sum(finances.values(), Decimal("0")),
            finance_collected_by=_clean(request.finance_collected_by),
            testimonies=_clean(request.testimonies),
            monthly_plans=_clean(request.monthly_plans),
            challenges=_clean(request.challenges),
            soul_winning_records=[r.model_dump(mode="json") for r in request.soul_winning_records],
            pastors_remarks=_clean(request.pastors_remarks) if user_role in PASTOR_ROLES else None,
            other_info=_clean(request.other_info),
            photo_urls=list(request.photo_urls),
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
