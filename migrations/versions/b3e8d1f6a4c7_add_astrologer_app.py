"""Jyotishasha Astrologer app: subscriptions and AI answers

Revision ID: b3e8d1f6a4c7
Revises: a6d2f8c4e1b9
Create Date: 2027-01-02

Two new tables; nothing that exists is touched.
"""
from alembic import op
import sqlalchemy as sa

revision = "b3e8d1f6a4c7"
down_revision = "a6d2f8c4e1b9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "astrologer_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("app_token_hash", sa.String(64), nullable=False),
        sa.Column("product", sa.String(40), nullable=False),
        sa.Column("order_id", sa.String(64), nullable=True),
        sa.Column("balance_order_id", sa.String(64), nullable=True),
        sa.Column("used_units", sa.BigInteger(), nullable=False),
        sa.Column("auto_renew", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_astrologer_subscriptions_app_token_hash", "astrologer_subscriptions", ["app_token_hash"])
    op.create_table(
        "astrologer_asks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("subscription_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("answer", sa.JSON(), nullable=True),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("subscription_id", "request_id", name="uq_astrologer_ask"),
    )
    op.create_index("ix_astrologer_asks_created_at", "astrologer_asks", ["created_at"])


def downgrade():
    op.drop_table("astrologer_asks")
    op.drop_table("astrologer_subscriptions")
