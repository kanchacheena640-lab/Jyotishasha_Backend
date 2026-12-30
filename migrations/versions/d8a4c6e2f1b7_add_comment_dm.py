"""Comment-to-DM tables: keyword rules, replied comments, renewed Instagram token

Revision ID: d8a4c6e2f1b7
Revises: c5d9f2a7e1b4
Create Date: 2026-12-27

Adds three new tables only; nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "d8a4c6e2f1b7"
down_revision = "c5d9f2a7e1b4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "comment_dm_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("keywords", sa.String(300), nullable=False),
        sa.Column("link", sa.String(500), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "comment_dm_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("platform", sa.String(10), nullable=False),
        sa.Column("comment_id", sa.String(100), nullable=False, unique=True),
        sa.Column("media_id", sa.String(100), nullable=True),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("comment_dm_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("keyword", sa.String(100), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("error", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_comment_dm_events_status", "comment_dm_events", ["status"])
    op.create_table(
        "comment_dm_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("platform", sa.String(10), nullable=False, unique=True),
        sa.Column("token_encrypted", sa.Text(), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("comment_dm_tokens")
    op.drop_index("ix_comment_dm_events_status", table_name="comment_dm_events")
    op.drop_table("comment_dm_events")
    op.drop_table("comment_dm_rules")
