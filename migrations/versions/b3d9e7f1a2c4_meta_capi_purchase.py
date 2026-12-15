"""Meta Conversions API: browser match keys on order_attributions + delivery log.

Revision ID: b3d9e7f1a2c4
Revises: 5fc8c73428f1
"""
from alembic import op
import sqlalchemy as sa

revision = "b3d9e7f1a2c4"
down_revision = "5fc8c73428f1"
branch_labels = None
depends_on = None


def upgrade():
    # Real browser identifiers, captured at order creation only when the
    # buyer's advertising consent allows it (see order_attribution.py).
    op.add_column("order_attributions", sa.Column("fbp", sa.String(256), nullable=True))
    op.add_column("order_attributions", sa.Column("fbc", sa.String(512), nullable=True))
    op.add_column("order_attributions", sa.Column("client_ip_address", sa.String(64), nullable=True))
    op.add_column("order_attributions", sa.Column("client_user_agent", sa.String(512), nullable=True))

    # One row per Order: the durable record of the server Purchase sent to
    # Meta. Status 'sent' is final; 'failed' rows are retried by the CLI
    # sender until MAX_ATTEMPTS.
    op.create_table(
        "meta_capi_deliveries",
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("event_id", sa.String(40), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.String(200), nullable=True),
        sa.Column("events_received", sa.Integer(), nullable=True),
        sa.Column("first_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_table("meta_capi_deliveries")
    for col in ("client_user_agent", "client_ip_address", "fbc", "fbp"):
        op.drop_column("order_attributions", col)
