"""Seed the Rs51 Personal Numerology Report product (generator numerology_v1)

Revision ID: a9c4e2f17b36
Revises: e5b1c8d4a2f7
Create Date: 2026-12-08

Adds ONE report_products row. DOB-only report: order validation requires
name/email/phone/dob (modules/payments/order_service.py), generation lives in
modules/numerology_report/. active=True so a verified test purchase can run;
the website keeps its buy button disabled until that purchase is verified.
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "a9c4e2f17b36"
down_revision = "e5b1c8d4a2f7"
branch_labels = None
depends_on = None

_NUMEROLOGY_PRODUCT = ("numerology_report", "Personal Numerology Report", 51)


def upgrade():
    slug, name, price = _NUMEROLOGY_PRODUCT
    op.get_bind().execute(sa.text(
        "INSERT INTO report_products (report_slug, name, price, currency, active, generator, "
        "prompt_template_id, delivery_type) VALUES (:slug, :name, :price, 'INR', true, 'numerology_v1', "
        ":slug, 'EMAIL_PDF') ON CONFLICT (report_slug) DO NOTHING"
    ), {"slug": slug, "name": name, "price": price})


def downgrade():
    op.get_bind().execute(sa.text("DELETE FROM report_products WHERE report_slug = :slug"),
                          {"slug": _NUMEROLOGY_PRODUCT[0]})
