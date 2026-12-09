"""Daily reminders to cell leaders whose weekly report is still missing.

Runs once a day (see main.py). A leader is reminded every day after their
cell's meeting day until the report is in, up to Saturday, the deadline.
Cells meet on Monday by default, so most leaders hear from Tuesday on.
"""

import logging
from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import Cell, CellReport, Notification, User
from services.notification_service import notify_user
from utils.helpers import REPORT_TZ, local_today, week_start_for

logger = logging.getLogger(__name__)

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SATURDAY = 5


def should_remind(meeting_day: Optional[str], today: date) -> bool:
    """True from the day after the meeting up to and including Saturday."""
    weekday = today.weekday()
    meeting = DAYS.index(meeting_day) if meeting_day in DAYS else 0
    return meeting < weekday <= SATURDAY


def reminder_text(cell_name: str, today: date) -> str:
    if today.weekday() == SATURDAY:
        return (f"Today is the last day to submit the {cell_name} report for this week. "
                "It only takes a few minutes.")
    return f"Your {cell_name} report for this week is still missing. Please submit it by Saturday."


async def _leader_of(session: AsyncSession, cell: Cell) -> Optional[User]:
    if cell.leader_id:
        leader = await session.get(User, cell.leader_id)
        if leader and leader.is_active:
            return leader
    return await session.scalar(
        select(User)
        .where(User.cell_id == cell.id, User.role == "cell_leader", User.is_active.is_(True))
        .order_by(User.created_at)
        .limit(1)
    )


async def send_report_reminders(session: AsyncSession, today: Optional[date] = None) -> int:
    """Remind every leader whose report is due and missing. Returns how many
    were reminded. Safe to run more than once a day: nobody is reminded twice
    on the same day."""
    today = today or local_today()
    week_start = week_start_for(today)
    day_start = datetime.combine(today, time.min, tzinfo=REPORT_TZ)

    reported = select(CellReport.cell_id).where(CellReport.week_start_date == week_start)
    cells = (await session.execute(
        select(Cell).where(Cell.is_active.is_(True), Cell.id.not_in(reported))
    )).scalars().all()

    sent = 0
    for cell in cells:
        if not should_remind(cell.default_meeting_day, today):
            continue
        leader = await _leader_of(session, cell)
        if not leader:
            continue
        already = await session.scalar(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == leader.id,
                Notification.type == "submission_reminder",
                Notification.created_at >= day_start,
            )
        )
        if already:
            continue
        await notify_user(session, leader, reminder_text(cell.name, today),
                          "submission_reminder", title="Weekly report",
                          data={"cell_id": str(cell.id)})
        sent += 1
    logger.info("Report reminders sent: %s", sent)
    return sent
