"""Zodory app: the seven-day streak and the question it earns

Revision ID: e4b7c1d9a2f8
Revises: d7e2a9c4b1f6
Create Date: 2027-01-01

Adds four columns to zodory_wallets only, each empty or 0 for what is there.
"""
from alembic import op
import sqlalchemy as sa

revision = "e4b7c1d9a2f8"
down_revision = "d7e2a9c4b1f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("zodory_wallets", sa.Column("gift", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("zodory_wallets", sa.Column("streak_days", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("zodory_wallets", sa.Column("streak_last", sa.Date(), nullable=True))
    op.add_column("zodory_wallets", sa.Column("freeze_day", sa.Date(), nullable=True))


def downgrade():
    for name in ("freeze_day", "streak_last", "streak_days", "gift"):
        op.drop_column("zodory_wallets", name)
