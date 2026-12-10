"""Seed the Rs101 Couple Numerology Report product (generator numerology_v1)

Revision ID: d4a7c2e9f1b6
Revises: c8e3f1a5b2d7
Create Date: 2026-12-10

Adds ONE report_products row. Two-DOB report: order validation requires
name/email/phone/dob plus partner.name/partner.dob (modules/payments/order_service.py);
generation lives in modules/numerology_report/couple.py. Same idiom as a9c4e2f17b36.
"""
from alembic import op
import sqlalchemy as sa

revision = "d4a7c2e9f1b6"
down_revision = "c8e3f1a5b2d7"
branch_labels = None
depends_on = None

_PRODUCT = ("couple_numerology_report", "Couple Numerology Report", 101)


def upgrade():
    slug, name, price = _PRODUCT
    op.get_bind().execute(sa.text(
        "INSERT INTO report_products (report_slug, name, price, currency, active, generator, "
        "prompt_template_id, delivery_type) VALUES (:slug, :name, :price, 'INR', true, 'numerology_v1', "
        ":slug, 'EMAIL_PDF') ON CONFLICT (report_slug) DO NOTHING"
    ), {"slug": slug, "name": name, "price": price})


def downgrade():
    op.get_bind().execute(sa.text("DELETE FROM report_products WHERE report_slug = :slug"), {"slug": _PRODUCT[0]})
