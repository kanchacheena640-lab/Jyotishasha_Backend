"""Daily notifications a user wants (app page "Reminders and notifications")

Revision ID: a6d2f8c4e1b9
Revises: e4b7c1d9a2f8
Create Date: 2027-01-02

Adds one new table only; nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "a6d2f8c4e1b9"
down_revision = "e4b7c1d9a2f8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notification_prefs",
        sa.Column("user_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("vrat", sa.Boolean(), nullable=False),
        sa.Column("panchang", sa.Boolean(), nullable=False),
        sa.Column("planets", sa.Boolean(), nullable=False),
        sa.Column("phone_dates", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("notification_prefs")
