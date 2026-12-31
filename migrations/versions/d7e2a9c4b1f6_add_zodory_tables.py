"""Zodory app: wallets, purchases, waiting answers and daily counts

Revision ID: d7e2a9c4b1f6
Revises: c5f8a1d3e9b7
Create Date: 2027-01-01

Adds four new tables only; nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "d7e2a9c4b1f6"
down_revision = "c5f8a1d3e9b7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "zodory_wallets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("free_day", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "zodory_purchases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("wallet_id", sa.Integer(), nullable=True),
        sa.Column("product", sa.String(40), nullable=False),
        sa.Column("order_id", sa.String(64), nullable=True),
        sa.Column("people", sa.JSON(), nullable=False),
        sa.Column("refunded_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_zodory_purchases_wallet_id", "zodory_purchases", ["wallet_id"])
    op.create_table(
        "zodory_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("wallet_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("answer", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("wallet_id", "request_id", name="uq_zodory_question"),
    )
    op.create_index("ix_zodory_questions_created_at", "zodory_questions", ["created_at"])
    op.create_table(
        "zodory_counts",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("name", sa.String(24), primary_key=True),
        sa.Column("detail", sa.String(24), primary_key=True),
        sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade():
    for name in ("zodory_counts", "zodory_questions", "zodory_purchases", "zodory_wallets"):
        op.drop_table(name)
