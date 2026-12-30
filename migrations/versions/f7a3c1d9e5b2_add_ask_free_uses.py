"""Ek Sawal Challenge: one free question per person

Revision ID: f7a3c1d9e5b2
Revises: e2b6d9f4a7c1
Create Date: 2026-12-30

Adds two new tables only; nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "f7a3c1d9e5b2"
down_revision = "e2b6d9f4a7c1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ask_free_uses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("person_key", sa.String(64), nullable=False, unique=True),
        sa.Column("channel", sa.String(8), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "ask_buyers",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("contact", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("ask_buyers")
    op.drop_table("ask_free_uses")
