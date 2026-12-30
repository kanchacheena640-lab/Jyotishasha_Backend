"""App challenge: did the free answer match, one more try, and shares in the weekly streak

Revision ID: c5f8a1d3e9b7
Revises: b3e7f2a9c4d6
Create Date: 2026-12-31

Only adds columns; the running code keeps working before and after it.
"""
from alembic import op
import sqlalchemy as sa

revision = "c5f8a1d3e9b7"
down_revision = "b3e7f2a9c4d6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ask_free_uses", sa.Column("birth_key", sa.String(64), nullable=True))
    op.add_column("ask_free_uses", sa.Column("verdict", sa.String(3), nullable=True))
    op.add_column("ask_free_uses", sa.Column("retried_at", sa.DateTime(), nullable=True))
    op.add_column("ask_free_uses", sa.Column("retry_verdict", sa.String(3), nullable=True))
    op.add_column("ask_streaks", sa.Column("shares", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("ask_streaks", sa.Column("last_share", sa.Date(), nullable=True))


def downgrade():
    for name in ("last_share", "shares"):
        op.drop_column("ask_streaks", name)
    for name in ("retry_verdict", "retried_at", "verdict", "birth_key"):
        op.drop_column("ask_free_uses", name)
