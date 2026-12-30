"""Challenge page: what each visit did

Revision ID: b3e7f2a9c4d6
Revises: a9d5e3c7f1b4
Create Date: 2026-12-31

Adds one new table only; nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "b3e7f2a9c4d6"
down_revision = "a9d5e3c7f1b4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ask_visit_steps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("visit_id", sa.String(64), nullable=False),
        sa.Column("step", sa.String(16), nullable=False),
        sa.Column("detail", sa.String(40), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("visit_id", "step", name="uq_ask_visit_step"),
    )
    op.create_index("ix_ask_visit_steps_created_at", "ask_visit_steps", ["created_at"])


def downgrade():
    op.drop_index("ix_ask_visit_steps_created_at", table_name="ask_visit_steps")
    op.drop_table("ask_visit_steps")
