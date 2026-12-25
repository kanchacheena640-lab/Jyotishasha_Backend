"""Seed the Rs499 quick-call consultation product (consultation_v1)

Revision ID: d4f2a8c6e1b3
Revises: a1d5e9c3b7f2
Create Date: 2026-12-18

15-20 minute call with "Best Astrologers from Jyotishasha", exact IST slot
booked and prepaid (modules/consultation/booking.py QUICK_CALL_SLUG).
USD $12 comes from geo_pricing.USD_PRICE_BY_SLUG. ON CONFLICT DO NOTHING;
downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "d4f2a8c6e1b3"
down_revision = "a1d5e9c3b7f2"
branch_labels = None
depends_on = None

SLUG = "consultation_quick_call"


def upgrade():
    op.get_bind().execute(sa.text(
        "INSERT INTO report_products (report_slug, name, price, currency, active, generator, "
        "prompt_template_id, delivery_type) VALUES (:slug, :name, 499, 'INR', true, 'consultation_v1', "
        ":slug, 'EMAIL_BOOKING') ON CONFLICT (report_slug) DO NOTHING"
    ), {"slug": SLUG, "name": "15-20 min Quick Call with Best Astrologers from Jyotishasha"})


def downgrade():
    op.get_bind().execute(sa.text("DELETE FROM report_products WHERE report_slug = :slug"), {"slug": SLUG})
