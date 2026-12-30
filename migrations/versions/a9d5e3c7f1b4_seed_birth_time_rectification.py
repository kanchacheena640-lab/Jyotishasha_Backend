"""Seed the Rs3999 Birth Time Rectification product (consultation_v1)

Revision ID: a9d5e3c7f1b4
Revises: f7a3c1d9e5b2
Create Date: 2026-12-31

Three sessions, booked and prepaid on /consultation (modules/consultation/booking.py RECTIFICATION_SLUG).
ON CONFLICT DO NOTHING; downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "a9d5e3c7f1b4"
down_revision = "f7a3c1d9e5b2"
branch_labels = None
depends_on = None

SLUG = "consultation_birth_time"


def upgrade():
    op.get_bind().execute(sa.text(
        "INSERT INTO report_products (report_slug, name, price, currency, active, generator, "
        "prompt_template_id, delivery_type) VALUES (:slug, :name, 3999, 'INR', true, 'consultation_v1', "
        ":slug, 'EMAIL_BOOKING') ON CONFLICT (report_slug) DO NOTHING"
    ), {"slug": SLUG, "name": "Birth Time Rectification (3 sessions)"})


def downgrade():
    op.get_bind().execute(sa.text("DELETE FROM report_products WHERE report_slug = :slug"), {"slug": SLUG})
