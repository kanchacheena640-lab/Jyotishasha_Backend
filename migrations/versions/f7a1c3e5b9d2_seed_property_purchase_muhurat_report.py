"""Seed the Rs99 property purchase + registry muhurat (by Kundali) report product

Revision ID: f7a1c3e5b9d2
Revises: e4b8c2d6f1a3
Create Date: 2026-12-17

Adds ONE report_products row (generator standard_v1, routed in tasks.py by slug to
modules/payments/personal_muhurat_report.py: deterministic PDF from the buyer's chart, no AI).
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "f7a1c3e5b9d2"
down_revision = "e4b8c2d6f1a3"
branch_labels = None
depends_on = None

_PRODUCT = ("property_purchase_muhurat_report", "Best Time to Buy Land or a Home and Do the Registry", 99)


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
