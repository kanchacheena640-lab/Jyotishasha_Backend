"""Seed the Rs199 Lal Kitab Kundli report product (standard_v1 pipeline)

Revision ID: e5b8d3a1c7f2
Revises: d4a7c2e9f1b6
Create Date: 2026-12-13

Adds ONE report_products row. Uses the main report pipeline (tasks.py, generator
standard_v1) with its own evidence/narrative modules (modules/payments/lal_kitab_*.py).
Order validation requires a valid birth time and birth coordinates.
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "e5b8d3a1c7f2"
down_revision = "d4a7c2e9f1b6"
branch_labels = None
depends_on = None

_PRODUCT = ("lal_kitab_report", "Lal Kitab Kundli Report", 199)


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
