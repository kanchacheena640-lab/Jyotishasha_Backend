"""Customer emails: unpaid-order reminder and review request log

Revision ID: e2b6d9f4a7c1
Revises: d4f2a8c6e1b3
Create Date: 2026-12-30

Adds one new table only; nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "e2b6d9f4a7c1"
down_revision = "d4f2a8c6e1b3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customer_emails",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="sending"),
        sa.Column("error", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("order_id", "kind", name="uq_customer_emails_order_kind"),
    )


def downgrade():
    op.drop_table("customer_emails")
