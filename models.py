# models.py - SQLAlchemy ORM Models

from sqlalchemy import (
    Column, String, Integer, Boolean, DateTime, Date, Time,
    Numeric, Text, ForeignKey, CheckConstraint, UniqueConstraint, Index, LargeBinary
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import uuid

Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 1: REGIONS
# ═══════════════════════════════════════════════════════════════════════════════

class Region(Base):
    __tablename__ = "regions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    zones = relationship("Zone", back_populates="region", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Region(name={self.name})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 2: ZONES
# ═══════════════════════════════════════════════════════════════════════════════

class Zone(Base):
    __tablename__ = "zones"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    region_id = Column(UUID(as_uuid=True), ForeignKey("regions.id", ondelete="CASCADE"), nullable=True)
    zonal_pastor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    zonal_admin_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    location = Column(String(200), nullable=True)  # ← ADD THIS LINE
    description = Column(Text, nullable=True) 
    login_code = Column(String(50), nullable=True, unique=True)

    __table_args__ = (UniqueConstraint('name', 'region_id', name='uq_zone_name_region'),)

    region = relationship("Region", back_populates="zones")
    fellowships = relationship("Fellowship", back_populates="zone", cascade="all, delete-orphan")
    zonal_pastor = relationship("User", foreign_keys=[zonal_pastor_id], back_populates="zones_as_pastor")
    zonal_admin = relationship("User", foreign_keys=[zonal_admin_id], back_populates="zones_as_admin")

    def __repr__(self):
        return f"<Zone(name={self.name})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 3: FELLOWSHIPS
# ═══════════════════════════════════════════════════════════════════════════════

class Fellowship(Base):
    __tablename__ = "fellowships"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    location = Column(String(200), nullable=True)
    zone_id = Column(UUID(as_uuid=True), ForeignKey("zones.id", ondelete="CASCADE"), nullable=False, index=True)
    pastor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    login_code = Column(String(50), nullable=True, unique=True)

    __table_args__ = (UniqueConstraint('name', 'zone_id', name='uq_fellowship_name_zone'),)

    zone = relationship("Zone", back_populates="fellowships")
    senior_cells = relationship("SeniorCell", back_populates="fellowship", cascade="all, delete-orphan")
    pastor = relationship("User", foreign_keys=[pastor_id], back_populates="fellowships_led")

    def __repr__(self):
        return f"<Fellowship(name={self.name}, location={self.location})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 4: SENIOR_CELLS
# ═══════════════════════════════════════════════════════════════════════════════

class SeniorCell(Base):
    __tablename__ = "senior_cells"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    fellowship_id = Column(UUID(as_uuid=True), ForeignKey("fellowships.id", ondelete="CASCADE"), nullable=False, index=True)
    leader_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    leader_name = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    login_code = Column(String(50), nullable=True, unique=True)

    __table_args__ = (UniqueConstraint('name', 'fellowship_id', name='uq_senior_cell_name_fellowship'),)

    fellowship = relationship("Fellowship", back_populates="senior_cells")
    cells = relationship("Cell", back_populates="senior_cell", cascade="all, delete-orphan")
    leader = relationship("User", foreign_keys=[leader_id], back_populates="senior_cells_led")

    def __repr__(self):
        return f"<SeniorCell(name={self.name})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 5: CELLS
# ═══════════════════════════════════════════════════════════════════════════════

class Cell(Base):
    __tablename__ = "cells"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    senior_cell_id = Column(UUID(as_uuid=True), ForeignKey("senior_cells.id", ondelete="CASCADE"), nullable=False, index=True)
    leader_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    leader_name = Column(String(100), nullable=True)
    default_meeting_day = Column(String(20), default="monday", nullable=False)
    actual_meeting_day = Column(String(20), nullable=True)
    meeting_time = Column(Time, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    login_code = Column(String(50), nullable=True, unique=True)

    __table_args__ = (
        UniqueConstraint('name', 'senior_cell_id', name='uq_cell_name_senior_cell'),
        CheckConstraint(
            "default_meeting_day IN ('monday','tuesday','wednesday','thursday','friday','saturday','sunday')",
            name='check_default_meeting_day'
        ),
    )

    senior_cell = relationship("SeniorCell", back_populates="cells")
    leader = relationship("User", foreign_keys=[leader_id], back_populates="cells_led")
    cell_reports = relationship("CellReport", back_populates="cell", cascade="all, delete-orphan")
    members = relationship("CellMember", back_populates="cell", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Cell(name={self.name}, day={self.default_meeting_day})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 6: USERS
# ═══════════════════════════════════════════════════════════════════════════════

class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(20), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    pin_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, default="cell_leader")
    cell_id = Column(UUID(as_uuid=True), ForeignKey("cells.id", ondelete="SET NULL"), nullable=True, index=True)
    senior_cell_id = Column(UUID(as_uuid=True), ForeignKey("senior_cells.id", ondelete="SET NULL"), nullable=True, index=True)
    fellowship_id = Column(UUID(as_uuid=True), ForeignKey("fellowships.id", ondelete="SET NULL"), nullable=True, index=True)
    zone_id = Column(UUID(as_uuid=True), ForeignKey("zones.id", ondelete="SET NULL"), nullable=True, index=True)
    fcm_token = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    last_login = Column(DateTime(timezone=True), nullable=True)
    login_code = Column(String(50), nullable=True, unique=True)
    # Profile details the user can edit themselves
    email = Column(String(120), nullable=True)
    photo_url = Column(String(1000), nullable=True)
    # User preferences
    preferred_locale = Column(String(10), nullable=True)
    preferred_currency = Column(String(10), nullable=True)

    # Account security
    must_change_pin = Column(Boolean, nullable=False, default=True, server_default="true")
    pin_changed_at = Column(DateTime(timezone=True), nullable=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    locked_until = Column(DateTime(timezone=True), nullable=True)
    # Bumped on PIN change/reset and deactivation to revoke issued tokens
    token_version = Column(Integer, nullable=False, default=0, server_default="0")

    __table_args__ = (
        CheckConstraint(
            "role IN ('cell_leader','senior_cell_leader','fellowship_pastor','zonal_pastor','zonal_admin','system_admin')",
            name='check_user_role'
        ),
    )

    # What org unit this user BELONGS TO (via their own FK columns)
    my_cell = relationship("Cell", foreign_keys=[cell_id])
    my_senior_cell = relationship("SeniorCell", foreign_keys=[senior_cell_id])
    my_fellowship = relationship("Fellowship", foreign_keys=[fellowship_id])
    my_zone = relationship("Zone", foreign_keys=[zone_id])

    # What this user LEADS (via FK on the other table pointing back to this user)
    cells_led = relationship("Cell", foreign_keys=[Cell.leader_id], back_populates="leader")
    senior_cells_led = relationship("SeniorCell", foreign_keys=[SeniorCell.leader_id], back_populates="leader")
    fellowships_led = relationship("Fellowship", foreign_keys=[Fellowship.pastor_id], back_populates="pastor")
    zones_as_pastor = relationship("Zone", foreign_keys=[Zone.zonal_pastor_id], back_populates="zonal_pastor")
    zones_as_admin = relationship("Zone", foreign_keys=[Zone.zonal_admin_id], back_populates="zonal_admin")

    # Reports & other
    submitted_reports = relationship("CellReport", foreign_keys="CellReport.submitted_by_id", back_populates="submitter", cascade="all, delete-orphan")
    sync_queue_items = relationship("SyncQueue", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User(phone={self.phone}, name={self.name}, role={self.role})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 7: CELL_REPORTS
# ═══════════════════════════════════════════════════════════════════════════════

class CellReport(Base):
    __tablename__ = "cell_reports"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cell_id = Column(UUID(as_uuid=True), ForeignKey("cells.id", ondelete="CASCADE"), nullable=False)
    # Renamed column to submitted_by_id to avoid clash with relationship name
    submitted_by_id = Column("submitted_by", UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    # Timing & Status
    meeting_date = Column(Date, nullable=False, index=True)
    week_start_date = Column(Date, nullable=False, index=True)
    week_end_date = Column(Date, nullable=False)
    actual_meeting_day = Column(String(20), nullable=True)
    submission_deadline = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), default="draft", nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    synced_from_offline = Column(Boolean, default=False)

    # Meeting Details
    meeting_week = Column(String(10), nullable=True)
    meeting_type = Column(String(50), nullable=True)
    meeting_duration = Column(Integer, nullable=True)
    bible_class_teachers = Column(JSONB, default=[], nullable=False)
    activities = Column(JSONB, default=[], nullable=False)

    # Attendance
    first_timers = Column(Integer, default=0)
    number_saved = Column(Integer, default=0)
    filled_holy_ghost = Column(Integer, default=0)
    total_attendance = Column(Integer, default=0)
    new_members = Column(Integer, default=0)
    souls_retained = Column(Integer, default=0)
    souls_won = Column(Integer, default=0)
    souls_on_tracker = Column(Integer, default=0)

    # Finances. Amounts are in `currency` (ISO 4217), the submitter's currency.
    currency = Column(String(3), nullable=False, default="XAF", server_default="XAF")
    finance_offerings = Column(Numeric(12, 2), default=0)
    finance_tithes = Column(Numeric(12, 2), default=0)
    finance_thanksgiving = Column(Numeric(12, 2), default=0)
    finance_seed = Column(Numeric(12, 2), default=0)
    finance_partnership = Column(Numeric(12, 2), default=0)
    finance_first_fruits = Column(Numeric(12, 2), default=0)
    finance_total = Column(Numeric(12, 2), default=0)
    finance_collected_by = Column(String(100), nullable=True)

    # Text Fields
    testimonies = Column(Text, nullable=True)
    monthly_plans = Column(Text, nullable=True)
    challenges = Column(Text, nullable=True)

    # Soul Winning
    soul_winning_records = Column(JSONB, default=[], nullable=False)

    # Optional
    pastors_remarks = Column(Text, nullable=True)
    other_info = Column(Text, nullable=True)
    photo_urls = Column(JSONB, default=[], nullable=False)
    # One entry per photo: {"url", "taken_at", "source": "camera" | "gallery"}
    photos = Column(JSONB, default=[], nullable=False)

    # Offline submissions carry a client-generated id, so a retried upload of
    # the same report is recognised instead of rejected or duplicated.
    client_id = Column(String(64), nullable=True, unique=True)
    # Leaders may correct a submitted report a limited number of times.
    edit_count = Column(Integer, nullable=False, default=0, server_default="0")

    # Review by the pastor (or senior cell leader)
    review_status = Column(String(20), nullable=False, default="pending", server_default="pending")
    review_remark = Column(Text, nullable=True)
    reviewed_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    # Audit
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint('cell_id', 'week_start_date', name='uq_cell_week'),
        CheckConstraint("status IN ('draft','submitted','late','overdue')", name='check_status'),
        CheckConstraint(
            "review_status IN ('pending','approved','changes_requested')", name='check_review_status'
        ),
    )

    cell = relationship("Cell", back_populates="cell_reports")
    submitter = relationship("User", foreign_keys=[submitted_by_id], back_populates="submitted_reports")
    reviewer = relationship("User", foreign_keys=[reviewed_by_id])

    def __repr__(self):
        return f"<CellReport(cell={self.cell_id}, week={self.week_start_date}, status={self.status})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 8: SYNC_QUEUE
# ═══════════════════════════════════════════════════════════════════════════════

class SyncQueue(Base):
    __tablename__ = "sync_queue"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    report_data = Column(JSONB, nullable=False)
    retry_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="sync_queue_items")

    def __repr__(self):
        return f"<SyncQueue(user={self.user_id}, retries={self.retry_count})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 9: NOTIFICATIONS
# ═══════════════════════════════════════════════════════════════════════════════

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    message = Column(Text, nullable=False)
    type = Column(String(50), nullable=False)
    # Extra context for the app, e.g. {"report_id": ...} for review messages
    data = Column(JSONB, nullable=True)
    fcm_token = Column(String(255), nullable=True)
    fcm_message_id = Column(String(255), nullable=True)
    is_read = Column(Boolean, default=False)
    is_sent = Column(Boolean, default=False)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        CheckConstraint(
            "type IN ('submission_reminder','overdue_alert','manual_nudge','meeting_reminder',"
            "'late_alert','report_review','report_approved')",
            name='check_notification_type'
        ),
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
    )

    user = relationship("User", back_populates="notifications")

    def __repr__(self):
        return f"<Notification(user={self.user_id}, type={self.type})>"
















# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 10: CELL_MEMBERS
# ═══════════════════════════════════════════════════════════════════════════════

class CellMember(Base):
    """A person who belongs to a cell. Managed by the cell's leader."""

    __tablename__ = "cell_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cell_id = Column(UUID(as_uuid=True), ForeignKey("cells.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(30), nullable=True)
    joined_on = Column(Date, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    cell = relationship("Cell", back_populates="members")

    def __repr__(self):
        return f"<CellMember(name={self.name})>"


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE 11: STORED_PHOTOS
# ═══════════════════════════════════════════════════════════════════════════════

class StoredPhoto(Base):
    """An uploaded image kept in the database.

    Used when no external object storage is configured. Images are resized on
    the device before upload, so each row is typically 100-300 KB.
    """

    __tablename__ = "stored_photos"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    content_type = Column(String(30), nullable=False)
    data = Column(LargeBinary, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
