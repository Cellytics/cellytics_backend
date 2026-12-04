"""Baseline schema (as deployed before Alembic was introduced).

For a NEW database, `alembic upgrade head` runs this to create every table.

For the EXISTING production database, which was created by hand, do not run
this revision. Mark it as already applied instead:

    alembic stamp 0001_baseline
    alembic upgrade head

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-23
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB
TS = sa.DateTime(timezone=True)


def _id():
    return sa.Column("id", UUID, primary_key=True)


def upgrade() -> None:
    op.create_table(
        "regions",
        _id(),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("description", sa.Text),
        sa.Column("created_at", TS),
    )

    # Units are created first without their FKs to users (users also reference
    # units); those FKs are added once the users table exists.
    op.create_table(
        "zones",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("region_id", UUID, sa.ForeignKey("regions.id", ondelete="CASCADE")),
        sa.Column("zonal_pastor_id", UUID),
        sa.Column("zonal_admin_id", UUID),
        sa.Column("created_at", TS),
        sa.Column("location", sa.String(200)),
        sa.Column("description", sa.Text),
        sa.Column("login_code", sa.String(50), unique=True),
        sa.UniqueConstraint("name", "region_id", name="uq_zone_name_region"),
    )
    op.create_table(
        "fellowships",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("location", sa.String(200)),
        sa.Column("zone_id", UUID, sa.ForeignKey("zones.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pastor_id", UUID),
        sa.Column("created_at", TS),
        sa.Column("login_code", sa.String(50), unique=True),
        sa.UniqueConstraint("name", "zone_id", name="uq_fellowship_name_zone"),
    )
    op.create_table(
        "senior_cells",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("fellowship_id", UUID, sa.ForeignKey("fellowships.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("leader_id", UUID),
        sa.Column("leader_name", sa.String(100)),
        sa.Column("created_at", TS),
        sa.Column("login_code", sa.String(50), unique=True),
        sa.UniqueConstraint("name", "fellowship_id", name="uq_senior_cell_name_fellowship"),
    )
    op.create_table(
        "cells",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("senior_cell_id", UUID, sa.ForeignKey("senior_cells.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("leader_id", UUID),
        sa.Column("leader_name", sa.String(100)),
        sa.Column("default_meeting_day", sa.String(20), nullable=False, server_default="monday"),
        sa.Column("actual_meeting_day", sa.String(20)),
        sa.Column("meeting_time", sa.Time),
        sa.Column("is_active", sa.Boolean, server_default=sa.true()),
        sa.Column("created_at", TS),
        sa.Column("login_code", sa.String(50), unique=True),
        sa.UniqueConstraint("name", "senior_cell_id", name="uq_cell_name_senior_cell"),
        sa.CheckConstraint(
            "default_meeting_day IN ('monday','tuesday','wednesday','thursday','friday','saturday','sunday')",
            name="check_default_meeting_day",
        ),
    )
    op.create_table(
        "users",
        _id(),
        sa.Column("phone", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("pin_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(50), nullable=False, server_default="cell_leader"),
        sa.Column("cell_id", UUID, sa.ForeignKey("cells.id", ondelete="SET NULL")),
        sa.Column("senior_cell_id", UUID, sa.ForeignKey("senior_cells.id", ondelete="SET NULL")),
        sa.Column("fellowship_id", UUID, sa.ForeignKey("fellowships.id", ondelete="SET NULL")),
        sa.Column("zone_id", UUID, sa.ForeignKey("zones.id", ondelete="SET NULL")),
        sa.Column("fcm_token", sa.String(255)),
        sa.Column("is_active", sa.Boolean, server_default=sa.true()),
        sa.Column("created_at", TS),
        sa.Column("last_login", TS),
        sa.Column("login_code", sa.String(50), unique=True),
        sa.Column("preferred_locale", sa.String(10)),
        sa.Column("preferred_currency", sa.String(10)),
        sa.CheckConstraint(
            "role IN ('cell_leader','senior_cell_leader','fellowship_pastor','zonal_pastor','zonal_admin','system_admin')",
            name="check_user_role",
        ),
    )

    for table, column in (
        ("zones", "zonal_pastor_id"),
        ("zones", "zonal_admin_id"),
        ("fellowships", "pastor_id"),
        ("senior_cells", "leader_id"),
        ("cells", "leader_id"),
    ):
        op.create_foreign_key(
            f"fk_{table}_{column}_users", table, "users", [column], ["id"], ondelete="SET NULL"
        )

    op.create_table(
        "cell_reports",
        _id(),
        sa.Column("cell_id", UUID, sa.ForeignKey("cells.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submitted_by", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("meeting_date", sa.Date, nullable=False),
        sa.Column("week_start_date", sa.Date, nullable=False),
        sa.Column("week_end_date", sa.Date, nullable=False),
        sa.Column("actual_meeting_day", sa.String(20)),
        sa.Column("submission_deadline", TS, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("submitted_at", TS),
        sa.Column("synced_from_offline", sa.Boolean, server_default=sa.false()),
        sa.Column("meeting_week", sa.String(10)),
        sa.Column("meeting_type", sa.String(50)),
        sa.Column("meeting_duration", sa.Integer),
        sa.Column("bible_class_teachers", JSONB, nullable=False, server_default="[]"),
        sa.Column("activities", JSONB, nullable=False, server_default="[]"),
        *[sa.Column(c, sa.Integer, server_default="0") for c in (
            "first_timers", "number_saved", "filled_holy_ghost", "total_attendance",
            "new_members", "souls_retained", "souls_won", "souls_on_tracker",
        )],
        *[sa.Column(c, sa.Numeric(12, 2), server_default="0") for c in (
            "finance_oblation", "finance_offerings", "finance_tithes", "finance_thanksgiving",
            "finance_seed", "finance_partnership", "finance_first_fruits", "finance_total",
        )],
        sa.Column("finance_collected_by", sa.String(100)),
        sa.Column("testimonies", sa.Text),
        sa.Column("monthly_plans", sa.Text),
        sa.Column("challenges", sa.Text),
        sa.Column("soul_winning_records", JSONB, nullable=False, server_default="[]"),
        sa.Column("pastors_remarks", sa.Text),
        sa.Column("other_info", sa.Text),
        sa.Column("photo_urls", JSONB, nullable=False, server_default="[]"),
        sa.Column("created_at", TS),
        sa.Column("updated_at", TS),
        sa.UniqueConstraint("cell_id", "week_start_date", name="uq_cell_week"),
        sa.CheckConstraint("status IN ('draft','submitted','late','overdue')", name="check_status"),
    )
    op.create_table(
        "sync_queue",
        _id(),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("report_data", JSONB, nullable=False),
        sa.Column("retry_count", sa.Integer, server_default="0"),
        sa.Column("last_error", sa.Text),
        sa.Column("created_at", TS),
    )
    op.create_table(
        "notifications",
        _id(),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("fcm_token", sa.String(255)),
        sa.Column("fcm_message_id", sa.String(255)),
        sa.Column("is_read", sa.Boolean, server_default=sa.false()),
        sa.Column("is_sent", sa.Boolean, server_default=sa.false()),
        sa.Column("sent_at", TS),
        sa.Column("created_at", TS),
        sa.CheckConstraint(
            "type IN ('submission_reminder','overdue_alert','manual_nudge','meeting_reminder','late_alert')",
            name="check_notification_type",
        ),
    )


def downgrade() -> None:
    for table in ("notifications", "sync_queue", "cell_reports"):
        op.drop_table(table)
    for table, column in (
        ("zones", "zonal_pastor_id"),
        ("zones", "zonal_admin_id"),
        ("fellowships", "pastor_id"),
        ("senior_cells", "leader_id"),
        ("cells", "leader_id"),
    ):
        op.drop_constraint(f"fk_{table}_{column}_users", table, type_="foreignkey")
    for table in ("users", "cells", "senior_cells", "fellowships", "zones", "regions"):
        op.drop_table(table)
