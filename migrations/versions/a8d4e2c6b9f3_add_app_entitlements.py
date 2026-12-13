"""Lal Kitab Upay tracker entitlements. Additive only.

Creates one new table, app_entitlements (no personal data: hashes, product, dates).
No existing table, column or row is altered; downgrade drops only this table.
"""
from alembic import op
import sqlalchemy as sa

revision = "a8d4e2c6b9f3"
down_revision = "f6c9e2b4d8a1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "app_entitlements",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=True),
        sa.Column("product", sa.String(100), nullable=True),
        sa.Column("redeem_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("purchased_at", sa.DateTime(), nullable=True),
        sa.Column("activated_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("source_hash", name="uq_app_entitlements_source_hash"),
        sa.UniqueConstraint("code_hash", name="uq_app_entitlements_code_hash"),
        sa.CheckConstraint("kind IN ('report','tracker_50')", name="ck_app_entitlements_kind"),
    )


def downgrade():
    op.drop_table("app_entitlements")
