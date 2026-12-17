"""Seed the Rs99 vehicle purchase muhurat (by Kundali) report product

Revision ID: e4b8c2d6f1a3
Revises: d1e7a3c9b5f2
Create Date: 2026-12-17

Adds ONE report_products row (generator standard_v1, routed in tasks.py by slug to
modules/payments/personal_muhurat_report.py: deterministic PDF from the buyer's chart, no AI).
Order validation requires the buyer's birth time and coordinates.
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "e4b8c2d6f1a3"
down_revision = "d1e7a3c9b5f2"
branch_labels = None
depends_on = None

_PRODUCT = ("vehicle_purchase_muhurat_report", "Best Time to Buy a Vehicle as per Your Kundali", 99)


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
