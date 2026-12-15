"""Install capture-only purchase outbox and historical replay fence.

Revision ID: 5fc8c73428f1
Revises: a8d4e2c6b9f3
"""
from alembic import op
import sqlalchemy as sa
from datetime import datetime, timezone

revision = "5fc8c73428f1"
down_revision = "a8d4e2c6b9f3"
branch_labels = None
depends_on = None


def upgrade():
    watermark = op.create_table(
        "purchase_capture_watermark",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("starts_at_utc", sa.DateTime(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_purchase_capture_one_watermark"),
    )
    op.bulk_insert(watermark, [{"id": 1, "starts_at_utc": datetime.now(timezone.utc).replace(tzinfo=None)}])
    op.create_table(
        "purchase_tracking_outbox",
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("transaction_id", sa.String(40), nullable=False, unique=True),
        sa.Column("paid_at_utc", sa.DateTime(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(10), nullable=False),
        sa.Column("report_slug", sa.String(100), nullable=False),
        sa.Column("analytics_consent", sa.Boolean(), nullable=True),
        sa.Column("advertising_consent", sa.Boolean(), nullable=True),
        sa.CheckConstraint("amount_paise > 0", name="ck_purchase_tracking_amount_positive"),
    )


def downgrade():
    op.drop_table("purchase_tracking_outbox")
    op.drop_table("purchase_capture_watermark")
