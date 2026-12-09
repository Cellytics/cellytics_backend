"""Report review and edits, offline idempotency, photos, members, profiles.

- cell_reports: currency, photo metadata, client_id (offline retries),
  edit_count, and the pastor's review (status, remark, reviewer, time).
- Oblation is the same giving as offerings: existing oblation amounts are
  added to offerings and the column is dropped.
- users: email and profile photo.
- cell_members: the people in each cell, managed by its leader.
- stored_photos: uploaded images when no external storage is configured.
- notifications: two new types for report reviews, and a data field.

Revision ID: 0003_reports_review_members
Revises: 0002_account_security
Create Date: 2026-12-09
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_reports_review_members"
down_revision = "0002_account_security"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB
TS = sa.DateTime(timezone=True)

OLD_TYPES = ("'submission_reminder','overdue_alert','manual_nudge','meeting_reminder','late_alert'")
NEW_TYPES = OLD_TYPES[:-1] + ",'report_review','report_approved'"


def upgrade() -> None:
    # ── cell_reports ─────────────────────────────────────────────────────────
    op.add_column("cell_reports", sa.Column("currency", sa.String(3), nullable=False,
                                            server_default="XAF"))
    op.add_column("cell_reports", sa.Column("photos", JSONB, nullable=False,
                                            server_default=sa.text("'[]'::jsonb")))
    op.add_column("cell_reports", sa.Column("client_id", sa.String(64)))
    op.create_unique_constraint("uq_cell_reports_client_id", "cell_reports", ["client_id"])
    op.add_column("cell_reports", sa.Column("edit_count", sa.Integer(), nullable=False,
                                            server_default="0"))
    op.add_column("cell_reports", sa.Column("review_status", sa.String(20), nullable=False,
                                            server_default="pending"))
    op.add_column("cell_reports", sa.Column("review_remark", sa.Text()))
    op.add_column("cell_reports", sa.Column(
        "reviewed_by_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("cell_reports", sa.Column("reviewed_at", TS))
    op.create_check_constraint(
        "check_review_status", "cell_reports",
        "review_status IN ('pending','approved','changes_requested')",
    )

    # Oblation is offerings under another name. Keep the money, drop the field.
    op.execute(
        "UPDATE cell_reports SET finance_offerings = "
        "COALESCE(finance_offerings, 0) + COALESCE(finance_oblation, 0) "
        "WHERE COALESCE(finance_oblation, 0) <> 0"
    )
    op.drop_column("cell_reports", "finance_oblation")

    # Existing photo URLs become photo entries without capture metadata.
    op.execute(
        "UPDATE cell_reports SET photos = ("
        "  SELECT COALESCE(jsonb_agg(jsonb_build_object('url', u)), '[]'::jsonb)"
        "  FROM jsonb_array_elements_text(photo_urls) AS u"
        ") WHERE jsonb_array_length(photo_urls) > 0"
    )

    # ── users ────────────────────────────────────────────────────────────────
    op.add_column("users", sa.Column("email", sa.String(120)))
    op.add_column("users", sa.Column("photo_url", sa.String(1000)))

    # ── cell_members ─────────────────────────────────────────────────────────
    op.create_table(
        "cell_members",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("cell_id", UUID, sa.ForeignKey("cells.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(30)),
        sa.Column("joined_on", sa.Date()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", TS),
    )
    op.create_index("ix_cell_members_cell_id", "cell_members", ["cell_id"])

    # ── stored_photos ────────────────────────────────────────────────────────
    op.create_table(
        "stored_photos",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("owner_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("content_type", sa.String(30), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", TS),
    )

    # ── notifications ────────────────────────────────────────────────────────
    op.add_column("notifications", sa.Column("data", JSONB))
    op.drop_constraint("check_notification_type", "notifications", type_="check")
    op.create_check_constraint("check_notification_type", "notifications",
                               f"type IN ({NEW_TYPES})")


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type IN ('report_review','report_approved')")
    op.drop_column("notifications", "data")
    op.drop_constraint("check_notification_type", "notifications", type_="check")
    op.create_check_constraint("check_notification_type", "notifications",
                               f"type IN ({OLD_TYPES})")

    op.drop_table("stored_photos")
    op.drop_index("ix_cell_members_cell_id", table_name="cell_members")
    op.drop_table("cell_members")
    op.drop_column("users", "photo_url")
    op.drop_column("users", "email")

    # Oblation amounts were merged into offerings and cannot be separated again.
    op.add_column("cell_reports", sa.Column("finance_oblation", sa.Numeric(12, 2),
                                            server_default="0"))
    op.drop_constraint("check_review_status", "cell_reports", type_="check")
    for column in ("reviewed_at", "reviewed_by_id", "review_remark", "review_status",
                   "edit_count"):
        op.drop_column("cell_reports", column)
    op.drop_constraint("uq_cell_reports_client_id", "cell_reports", type_="unique")
    for column in ("client_id", "photos", "currency"):
        op.drop_column("cell_reports", column)
