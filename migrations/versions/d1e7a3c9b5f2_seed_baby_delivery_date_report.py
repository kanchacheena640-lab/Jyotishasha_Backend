"""Seed the Rs199 Best Baby Delivery Date & Time report product

Revision ID: d1e7a3c9b5f2
Revises: b3d9e7f1a2c4
Create Date: 2026-12-16

Adds ONE report_products row (generator standard_v1, routed in tasks.py by slug to
modules/payments/delivery_date_report.py: deterministic PDF from the mother's chart, no AI).
Order validation requires the mother's birth time and coordinates.
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "d1e7a3c9b5f2"
down_revision = "b3d9e7f1a2c4"
branch_labels = None
depends_on = None

_PRODUCT = ("baby_delivery_date_report", "Best Baby Delivery Date & Time Report", 199)


def upgrade():
    slug, name, price = _PRODUCT
    op.get_bind().execute(sa.text(
        "INSERT INTO report_products (report_slug, name, price, currency, active, generator, "
        "prompt_template_id, delivery_type) VALUES (:slug, :name, :price, 'INR', true, 'standard_v1', "
        ":slug, 'EMAIL_PDF') ON CONFLICT (report_slug) DO NOTHING"
    ), {"slug": slug, "name": name, "price": price})


def downgrade():
    op.get_bind().execute(sa.text("DELETE FROM report_products WHERE report_slug = :slug"),
                          {"slug": _PRODUCT[0]})
