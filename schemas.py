# schemas.py - Pydantic models for request/response validation

from pydantic import BaseModel, Field, model_validator, validator
from typing import Optional, List, Dict, Any
from datetime import datetime, date, time
from decimal import Decimal
from uuid import UUID
from enum import Enum


# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS
# ═══════════════════════════════════════════════════════════════════════════════

class UserRole(str, Enum):
    system_admin = "system_admin"
    zonal_pastor = "zonal_pastor"
    zonal_admin = "zonal_admin"
    fellowship_pastor = "fellowship_pastor"
    senior_cell_leader = "senior_cell_leader"
    cell_leader = "cell_leader"


class CellStatus(str, Enum):
    draft = "draft"
    submitted = "submitted"
    late = "late"
    overdue = "overdue"


# ═══════════════════════════════════════════════════════════════════════════════
# AUTHENTICATION
# ═══════════════════════════════════════════════════════════════════════════════

def _validate_pin_format(v) -> str:
    if isinstance(v, int):
        v = str(v)
    if not isinstance(v, str) or len(v) != 6 or not v.isdigit():
        raise ValueError("PIN must be exactly 6 digits")
    return v


class LoginRequest(BaseModel):
    code: str = Field(..., max_length=50, description="Login code assigned to your unit (e.g. F1_SC2_C3)")
    pin: str = Field(..., description="6-digit PIN")

    @validator("code")
    def validate_code(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Code must not be empty")
        # Codes are matched case-insensitively; store and compare upper-case.
        return v.upper()

    @validator("pin", pre=True)
    def validate_pin(cls, v):
        return _validate_pin_format(v)


class UserResponse(BaseModel):
    id: str
    phone: str
    code: Optional[str] = None
    name: str
    role: UserRole
    cell_id: Optional[str] = None
    senior_cell_id: Optional[str] = None
    fellowship_id: Optional[str] = None
    zone_id: Optional[str] = None
    # Display names for the unit hierarchy (shown on the mobile home screen)
    cell_name: Optional[str] = None
    senior_cell_name: Optional[str] = None
    fellowship_name: Optional[str] = None
    zone_name: Optional[str] = None
    email: Optional[str] = None
    photo_url: Optional[str] = None
    is_active: bool
    must_change_pin: bool = False
    preferred_locale: Optional[str] = None
    preferred_currency: Optional[str] = None
    created_at: Optional[datetime] = None
    last_login: Optional[datetime] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ChangePinRequest(BaseModel):
    current_pin: str
    new_pin: str

    @validator("current_pin", "new_pin", pre=True)
    def validate_pins(cls, v):
        return _validate_pin_format(v)


class PinIssuedResponse(BaseModel):
    """Returned when an admin creates a user or resets a PIN.

    The PIN is shown once. It is not stored in plain text anywhere.
    """
    user_id: str
    name: str
    login_code: Optional[str] = None
    initial_pin: str
    message: str


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN - SHARED
# ═══════════════════════════════════════════════════════════════════════════════

def validate_phone_number(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    v = v.strip().replace(" ", "").replace("-", "")
    if not v:
        return None
    if not v.startswith("+") or not v[1:].isdigit() or not 8 <= len(v) <= 16:
        raise ValueError("Phone must be in international format, e.g. +237670000000")
    return v


def validate_login_code(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    v = v.strip().upper()
    if not v:
        return None
    if not 2 <= len(v) <= 30 or not all(c.isalnum() or c in "_-" for c in v):
        raise ValueError("Login code must be 2-30 letters, digits, underscores or hyphens")
    return v


class LeaderFields(BaseModel):
    """Optional leader to create together with a unit."""
    leader_phone: Optional[str] = Field(None, description="Create and assign a leader with this phone")
    leader_name: Optional[str] = Field(None, max_length=100)

    @validator("leader_phone")
    def _phone(cls, v):
        return validate_phone_number(v)


class IssuedLeader(BaseModel):
    """A leader account created with a unit. The PIN is shown only once."""
    user_id: str
    name: str
    phone: str
    login_code: Optional[str] = None
    initial_pin: str


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN - ZONE MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class ZoneCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=500)


class ZoneUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    login_code: Optional[str] = Field(None, description="Custom login code (system admin)")

    @validator("login_code")
    def _code(cls, v):
        return validate_login_code(v)


class ZoneResponse(BaseModel):
    id: str
    name: str
    location: Optional[str] = None
    description: Optional[str] = None
    login_code: Optional[str] = None
    created_at: Optional[datetime] = None


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN - FELLOWSHIP MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class FellowshipCreate(LeaderFields):
    name: str = Field(..., min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    zone_id: UUID = Field(..., description="Zone this fellowship belongs to")
    login_code: Optional[str] = Field(None, description="Optional custom login code")

    @validator("login_code")
    def _code(cls, v):
        return validate_login_code(v)


class FellowshipUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    zone_id: Optional[UUID] = Field(None, description="Move to another zone (system admin)")
    login_code: Optional[str] = Field(None, description="Custom login code (system admin)")

    @validator("login_code")
    def _code(cls, v):
        return validate_login_code(v)


class FellowshipResponse(BaseModel):
    id: str
    name: str
    location: Optional[str] = None
    zone_id: str
    login_code: Optional[str] = None
    pastor_name: Optional[str] = None
    created_at: Optional[datetime] = None
    leader: Optional[IssuedLeader] = None


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN - SENIOR CELL MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class SeniorCellCreate(LeaderFields):
    name: str = Field(..., min_length=1, max_length=100)
    fellowship_id: UUID = Field(..., description="Fellowship this senior cell belongs to")


class SeniorCellUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    leader_name: Optional[str] = Field(None, max_length=100)
    fellowship_id: Optional[UUID] = Field(None, description="Move to another fellowship (system admin)")
    login_code: Optional[str] = Field(None, description="Custom login code (system admin)")

    @validator("login_code")
    def _code(cls, v):
        return validate_login_code(v)


class SeniorCellResponse(BaseModel):
    id: str
    name: str
    fellowship_id: str
    login_code: Optional[str] = None
    leader_name: Optional[str] = None
    created_at: Optional[datetime] = None
    leader: Optional[IssuedLeader] = None


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN - CELL MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

MEETING_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _validate_meeting_day(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    if v.lower() not in MEETING_DAYS:
        raise ValueError(f"Meeting day must be one of {MEETING_DAYS}")
    return v.lower()


def _validate_meeting_time(v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    try:
        hour, minute = (int(p) for p in v.split(":")[:2])
        time(hour, minute)
    except (ValueError, TypeError):
        raise ValueError("Meeting time must be in HH:MM format (24-hour)")
    return f"{hour:02d}:{minute:02d}"


class CellCreate(LeaderFields):
    name: str = Field(..., min_length=1, max_length=100)
    senior_cell_id: UUID = Field(..., description="Senior cell this cell belongs to")
    default_meeting_day: str = Field("monday", description="Default meeting day: monday-sunday")
    meeting_time: Optional[str] = Field(None, description="Meeting time in HH:MM format")

    _day = validator("default_meeting_day", allow_reuse=True)(_validate_meeting_day)
    _time = validator("meeting_time", allow_reuse=True)(_validate_meeting_time)


class StructureCell(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    leader_name: Optional[str] = Field(None, max_length=100)
    leader_phone: Optional[str] = None
    default_meeting_day: str = "monday"

    _phone = validator("leader_phone", allow_reuse=True)(validate_phone_number)
    _day = validator("default_meeting_day", allow_reuse=True)(_validate_meeting_day)


class StructureSeniorCell(BaseModel):
    # Either an existing senior cell (id) to add cells to, or a new one (name)
    id: Optional[UUID] = None
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    leader_name: Optional[str] = Field(None, max_length=100)
    leader_phone: Optional[str] = None
    cells: List[StructureCell] = Field(default_factory=list, max_length=50)

    _phone = validator("leader_phone", allow_reuse=True)(validate_phone_number)

    @model_validator(mode="after")
    def _id_or_name(self):
        if not self.id and not (self.name or "").strip():
            raise ValueError("Each senior cell needs a name")
        return self


class StructureCreate(BaseModel):
    """Senior cells and cells for a fellowship, set up in one step."""
    fellowship_id: UUID
    senior_cells: List[StructureSeniorCell] = Field(..., min_length=1, max_length=50)


class IssuedLogin(BaseModel):
    unit_type: str  # senior_cell | cell
    unit_id: str
    unit_name: str
    parent_name: str
    login_code: str
    leader_name: Optional[str] = None
    leader_phone: Optional[str] = None
    initial_pin: Optional[str] = None


class CellUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    default_meeting_day: Optional[str] = None
    meeting_time: Optional[str] = None
    leader_name: Optional[str] = Field(None, max_length=100)
    is_active: Optional[bool] = None
    senior_cell_id: Optional[UUID] = Field(None, description="Move to another senior cell (system admin)")
    login_code: Optional[str] = Field(None, description="Custom login code (system admin)")

    _day = validator("default_meeting_day", allow_reuse=True)(_validate_meeting_day)
    _time = validator("meeting_time", allow_reuse=True)(_validate_meeting_time)

    @validator("login_code")
    def _code(cls, v):
        return validate_login_code(v)


class CellResponse(BaseModel):
    id: str
    name: str
    senior_cell_id: str
    default_meeting_day: str
    meeting_time: Optional[str] = None
    login_code: Optional[str] = None
    leader_name: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    leader: Optional[IssuedLeader] = None


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN - USER MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class UserCreate(BaseModel):
    phone: str = Field(..., description="Phone number with country code")
    name: str = Field(..., min_length=1, max_length=100)
    role: UserRole

    # Hierarchy assignment (required field depends on role)
    zone_id: Optional[UUID] = None
    fellowship_id: Optional[UUID] = None
    senior_cell_id: Optional[UUID] = None
    cell_id: Optional[UUID] = None

    @validator("phone")
    def validate_phone(cls, v):
        v = validate_phone_number(v)
        if not v:
            raise ValueError("Phone is required")
        return v

    @model_validator(mode="after")
    def validate_role_hierarchy(self):
        if self.role in {UserRole.zonal_admin, UserRole.zonal_pastor} and not self.zone_id:
            raise ValueError(f"{self.role.value} must have zone_id")
        if self.role == UserRole.fellowship_pastor and not self.fellowship_id:
            raise ValueError("fellowship_pastor must have fellowship_id")
        if self.role == UserRole.senior_cell_leader and not self.senior_cell_id:
            raise ValueError("senior_cell_leader must have senior_cell_id")
        if self.role == UserRole.cell_leader and not self.cell_id:
            raise ValueError("cell_leader must have cell_id")
        return self


class UserCreateResponse(BaseModel):
    user_id: str
    phone: str
    name: str
    role: UserRole
    login_code: Optional[str] = None
    initial_pin: str
    message: str


class UserUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    phone: Optional[str] = None
    is_active: Optional[bool] = None

    # Moving someone: a new role and/or the unit that role needs.
    role: Optional[UserRole] = None
    zone_id: Optional[UUID] = None
    fellowship_id: Optional[UUID] = None
    senior_cell_id: Optional[UUID] = None
    cell_id: Optional[UUID] = None

    # A personal login code (system admin). Null clears it, so the person
    # signs in with their unit's code again.
    login_code: Optional[str] = None

    @validator("phone")
    def _phone(cls, v):
        return validate_phone_number(v)

    @validator("login_code")
    def _code(cls, v):
        return validate_login_code(v)


# ═══════════════════════════════════════════════════════════════════════════════
# REPORTS
# ═══════════════════════════════════════════════════════════════════════════════

def NonNegInt():
    return Field(0, ge=0, le=100_000)


def Money():
    # Rounded to 2 places by the report service; floats from older app builds
    # are accepted and converted.
    return Field(Decimal("0"), ge=0, le=Decimal("9999999999"))


class ActivityRecord(BaseModel):
    activity_name: str = Field(..., max_length=100)
    duration_minutes: int = Field(0, ge=0, le=1440)
    handler: Optional[str] = Field(None, max_length=100)


class SoulWinningRecord(BaseModel):
    name: str = Field(..., max_length=100)
    phone: Optional[str] = Field(None, max_length=30)
    is_first_timer: bool = False
    follow_up_date: Optional[date] = None
    response: Optional[str] = Field(None, max_length=500)


MAX_REPORT_PHOTOS = 2


# Plain-http photo links are accepted only from a local development server.
_DEV_HOSTS = ("http://localhost", "http://127.0.0.1", "http://10.0.2.2", "http://test/")


def validate_photo_url(v: str) -> str:
    """Photo links must be https (http only from a local server, outside production)."""
    from config import get_settings

    allowed = ("https://",) if get_settings().is_production else ("https://", *_DEV_HOSTS)
    if not isinstance(v, str) or not v.startswith(allowed) or len(v) > 1000:
        raise ValueError("Photo URLs must be https URLs")
    return v


class ReportPhoto(BaseModel):
    url: str = Field(..., max_length=1000)
    # When the picture was taken (camera time, or the photo's EXIF date)
    taken_at: Optional[datetime] = None
    source: Optional[str] = Field(None, pattern="^(camera|gallery)$")

    @validator("url")
    def _url(cls, v):
        return validate_photo_url(v)


class CellReportSubmit(BaseModel):
    cell_id: UUID
    meeting_date: date
    # The week is derived from meeting_date on the server. These are accepted
    # for compatibility with existing app builds but ignored.
    week_start_date: Optional[date] = None
    week_end_date: Optional[date] = None
    actual_meeting_day: Optional[str] = Field(None, max_length=20)
    meeting_week: str = Field(..., max_length=10, description="Week 1-4")
    meeting_type: str = Field(..., max_length=50, description="Bible Study, Prayer Meeting, Evangelism, Planning")
    meeting_duration: int = Field(..., ge=0, le=1440, description="Minutes")

    # Bible class
    bible_class_teachers: List[str] = Field(default_factory=list, max_length=4)

    # Activities
    activities: List[ActivityRecord] = Field(default_factory=list, max_length=30)

    # Attendance
    first_timers: int = NonNegInt()
    number_saved: int = NonNegInt()
    filled_holy_ghost: int = NonNegInt()
    total_attendance: int = Field(..., ge=0, le=100_000)
    new_members: int = NonNegInt()
    souls_retained: int = NonNegInt()
    souls_won: int = NonNegInt()
    souls_on_tracker: int = NonNegInt()

    # Finances (exact decimals, never floats), in `currency`
    currency: str = Field("XAF", pattern=r"^[A-Z]{3}$")
    finance_offerings: Decimal = Money()
    finance_tithes: Decimal = Money()
    finance_thanksgiving: Decimal = Money()
    finance_seed: Decimal = Money()
    finance_partnership: Decimal = Money()
    finance_first_fruits: Decimal = Money()
    finance_collected_by: Optional[str] = Field(None, max_length=100)
    # Older app builds send oblation separately. It is the same giving as
    # offerings, so it is added to offerings.
    finance_oblation: Decimal = Field(Decimal("0"), ge=0, le=Decimal("9999999999"))

    # Text fields
    testimonies: Optional[str] = Field(None, max_length=5000)
    monthly_plans: Optional[str] = Field(None, max_length=5000)
    challenges: Optional[str] = Field(None, max_length=5000)
    soul_winning_records: List[SoulWinningRecord] = Field(default_factory=list, max_length=200)

    # Pastor section. Only kept when a fellowship pastor or above submits;
    # pastors otherwise add remarks via PATCH /reports/{id}/pastors-remarks.
    pastors_remarks: Optional[str] = Field(None, max_length=5000)
    other_info: Optional[str] = Field(None, max_length=5000)

    # Photos (FR-2.9: 1-2 per report), uploaded via /api/uploads/report-photo.
    # New clients send `photos` with capture details; older ones `photo_urls`.
    photos: List[ReportPhoto] = Field(default_factory=list, max_length=MAX_REPORT_PHOTOS)
    photo_urls: List[str] = Field(default_factory=list, max_length=MAX_REPORT_PHOTOS)

    # Set by the apps for every report, so an offline retry is idempotent.
    client_id: Optional[str] = Field(None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    # True when the report was written offline and sent later by the outbox.
    synced_from_offline: bool = False

    @validator("bible_class_teachers", each_item=True)
    def _teacher_len(cls, v):
        if v is not None and len(v) > 100:
            raise ValueError("Teacher name too long")
        return v

    @validator("photo_urls", each_item=True)
    def _photo_url(cls, v):
        return validate_photo_url(v)

    def photo_entries(self) -> List[dict]:
        """Photos as stored on the report, whichever field the client used."""
        if self.photos:
            return [p.model_dump(mode="json") for p in self.photos]
        return [{"url": url} for url in self.photo_urls]


class PastorsRemarksUpdate(BaseModel):
    pastors_remarks: Optional[str] = Field(None, max_length=5000)


class ReportReview(BaseModel):
    """A pastor's decision on a report."""
    action: str = Field(..., pattern="^(approve|request_changes)$")
    remark: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _remark_for_changes(self):
        if self.action == "request_changes" and not (self.remark or "").strip():
            raise ValueError("Say what needs to change in the remark")
        return self


# ═══════════════════════════════════════════════════════════════════════════════
# CELL MEMBERS & PROFILE
# ═══════════════════════════════════════════════════════════════════════════════

class CellMemberCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    phone: Optional[str] = Field(None, max_length=30)
    joined_on: Optional[date] = None


class CellMemberUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    phone: Optional[str] = Field(None, max_length=30)
    joined_on: Optional[date] = None
    is_active: Optional[bool] = None


class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    phone: Optional[str] = None
    email: Optional[str] = Field(None, max_length=120, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")
    photo_url: Optional[str] = Field(None, max_length=1000)

    @validator("phone")
    def _phone(cls, v):
        return validate_phone_number(v)

    @validator("photo_url")
    def _photo(cls, v):
        return validate_photo_url(v) if v else v


class CellReportResponse(BaseModel):
    id: str
    cell_id: str
    status: CellStatus
    submitted_at: Optional[datetime]
    submission_deadline: datetime
    message: str
    edits_remaining: int = 0

    class Config:
        from_attributes = True


# ═══════════════════════════════════════════════════════════════════════════════
# DASHBOARDS
# ═══════════════════════════════════════════════════════════════════════════════

class CellStatusSummary(BaseModel):
    cell_id: str
    cell_name: str
    leader_name: Optional[str]
    status: str
    attendance: int
    souls_won: int
    finance: float


class SeniorCellDashboard(BaseModel):
    dashboard_type: str = "senior_cell_leader"
    senior_cell_id: str
    senior_cell_name: str
    week_start: str
    week_end: str
    total_cells: int
    cells_reported: int
    submission_rate_percent: float
    total_attendance: int
    total_souls_won: int
    total_finances: float
    cells: List[CellStatusSummary]


class FellowshipDashboard(BaseModel):
    dashboard_type: str = "fellowship_pastor"
    fellowship_id: str
    fellowship_name: str
    location: Optional[str]
    week_start: str
    week_end: str
    total_cells: int
    cells_reported: int
    submission_rate_percent: float
    total_attendance: int
    total_souls_won: int
    total_finances: float


class ZoneDashboard(BaseModel):
    dashboard_type: str = "zonal_admin"
    zone_id: str
    zone_name: str
    week_start: str
    week_end: str
    total_cells: int
    cells_reported: int
    submission_rate_percent: float
    total_attendance: int
    total_souls_won: int
    total_finances: float


class ReportAdminUpdate(BaseModel):
    """A system admin's correction of any report. Only the fields sent change;
    the leader's edit limits do not apply."""
    meeting_date: Optional[date] = None
    meeting_type: Optional[str] = Field(None, max_length=50)
    meeting_duration: Optional[int] = Field(None, ge=0, le=1440)
    first_timers: Optional[int] = Field(None, ge=0, le=100_000)
    number_saved: Optional[int] = Field(None, ge=0, le=100_000)
    filled_holy_ghost: Optional[int] = Field(None, ge=0, le=100_000)
    total_attendance: Optional[int] = Field(None, ge=0, le=100_000)
    new_members: Optional[int] = Field(None, ge=0, le=100_000)
    souls_retained: Optional[int] = Field(None, ge=0, le=100_000)
    souls_won: Optional[int] = Field(None, ge=0, le=100_000)
    souls_on_tracker: Optional[int] = Field(None, ge=0, le=100_000)
    currency: Optional[str] = Field(None, pattern=r"^[A-Z]{3}$")
    finance_offerings: Optional[Decimal] = Field(None, ge=0, le=Decimal("9999999999"))
    finance_tithes: Optional[Decimal] = Field(None, ge=0, le=Decimal("9999999999"))
    finance_thanksgiving: Optional[Decimal] = Field(None, ge=0, le=Decimal("9999999999"))
    finance_seed: Optional[Decimal] = Field(None, ge=0, le=Decimal("9999999999"))
    finance_partnership: Optional[Decimal] = Field(None, ge=0, le=Decimal("9999999999"))
    finance_first_fruits: Optional[Decimal] = Field(None, ge=0, le=Decimal("9999999999"))
    finance_collected_by: Optional[str] = Field(None, max_length=100)
    testimonies: Optional[str] = Field(None, max_length=5000)
    monthly_plans: Optional[str] = Field(None, max_length=5000)
    challenges: Optional[str] = Field(None, max_length=5000)
    other_info: Optional[str] = Field(None, max_length=5000)
    pastors_remarks: Optional[str] = Field(None, max_length=5000)
    status: Optional[str] = Field(None, pattern=r"^(submitted|late)$")
    review_status: Optional[str] = Field(None, pattern=r"^(pending|approved|changes_requested)$")
