from datetime import date, datetime, time, timedelta, timezone

# Cells meet on Monday by default and reports are due by the end of the
# Saturday of the meeting week (the deadline is 00:00 on Sunday). Corrections
# to a submitted report close at the same moment. Cellytics runs in Cameroon
# (West Africa Time, UTC+1, no daylight saving), so times are computed there.
REPORT_TZ = timezone(timedelta(hours=1), "WAT")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_aware(dt):
    """Treat a naive datetime as UTC. Postgres returns aware values; this keeps
    comparisons safe if a driver ever returns naive ones."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_locked(locked_until) -> bool:
    return bool(locked_until and as_aware(locked_until) > utcnow())


def week_start_for(d: date) -> date:
    """Monday of the week containing d."""
    return d - timedelta(days=d.weekday())


def calculate_week_boundaries(meeting_date: date) -> tuple:
    """Return (week_start Monday, week_end Sunday, deadline) for a meeting date.

    The deadline is timezone-aware: the end of Saturday, local time.
    """
    week_start = week_start_for(meeting_date)
    week_end = week_start + timedelta(days=6)
    deadline = datetime.combine(week_end, time(0, 0), tzinfo=REPORT_TZ)
    return week_start, week_end, deadline


def local_today() -> date:
    """Today's date in the reporting timezone."""
    return datetime.now(REPORT_TZ).date()


def get_current_week() -> tuple:
    """Current week's Monday and Sunday, in the reporting timezone."""
    today = local_today()
    monday = week_start_for(today)
    return monday, monday + timedelta(days=6)
