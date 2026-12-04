"""Account security: forced PIN change, lockout, token revocation, indexes.

Every existing user is flagged must_change_pin, because until now every
account shared the same default PIN. Issue new PINs with
scripts/issue_pins.py after running this migration.

Revision ID: 0002_account_security
Revises: 0001_baseline
Create Date: 2026-11-23
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_account_security"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("must_change_pin", sa.Boolean(), nullable=False,
                                     server_default=sa.true()))
    op.add_column("users", sa.Column("pin_changed_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("failed_login_attempts", sa.Integer(), nullable=False,
                                     server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False,
                                     server_default="0"))

    # Existing rows got must_change_pin = true from the server default above.
    # Bump token_version too, so every token issued before this migration
    # (signed with the leaked secret, 30-day expiry) stops working.
    op.execute("UPDATE users SET token_version = token_version + 1")

    # Indexes for the hot query paths (login lookups, scoping, dashboards).
    op.create_index("ix_users_cell_id", "users", ["cell_id"], if_not_exists=True)
    op.create_index("ix_users_senior_cell_id", "users", ["senior_cell_id"], if_not_exists=True)
    op.create_index("ix_users_fellowship_id", "users", ["fellowship_id"], if_not_exists=True)
    op.create_index("ix_users_zone_id", "users", ["zone_id"], if_not_exists=True)
    op.create_index("ix_fellowships_zone_id", "fellowships", ["zone_id"], if_not_exists=True)
    op.create_index("ix_senior_cells_fellowship_id", "senior_cells", ["fellowship_id"], if_not_exists=True)
    op.create_index("ix_cells_senior_cell_id", "cells", ["senior_cell_id"], if_not_exists=True)
    op.create_index("ix_cell_reports_week_start_date", "cell_reports", ["week_start_date"], if_not_exists=True)
    op.create_index("ix_cell_reports_meeting_date", "cell_reports", ["meeting_date"], if_not_exists=True)
    op.create_index("ix_notifications_user_id_created_at", "notifications",
                    ["user_id", "created_at"], if_not_exists=True)


def downgrade() -> None:
    for name, table in (
        ("ix_notifications_user_id_created_at", "notifications"),
        ("ix_cell_reports_meeting_date", "cell_reports"),
        ("ix_cell_reports_week_start_date", "cell_reports"),
        ("ix_cells_senior_cell_id", "cells"),
        ("ix_senior_cells_fellowship_id", "senior_cells"),
        ("ix_fellowships_zone_id", "fellowships"),
        ("ix_users_zone_id", "users"),
        ("ix_users_fellowship_id", "users"),
        ("ix_users_senior_cell_id", "users"),
        ("ix_users_cell_id", "users"),
    ):
        op.drop_index(name, table_name=table, if_exists=True)
    for column in ("token_version", "locked_until", "failed_login_attempts",
                   "pin_changed_at", "must_change_pin"):
        op.drop_column("users", column)
