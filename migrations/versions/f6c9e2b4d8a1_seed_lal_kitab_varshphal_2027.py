"""Seed the Rs99 Lal Kitab Varshphal 2027 report product (standard_v1 pipeline)

Revision ID: f6c9e2b4d8a1
Revises: e5b8d3a1c7f2
Create Date: 2026-12-13

Adds ONE report_products row. Uses the main report pipeline (tasks.py, generator standard_v1)
with modules/payments/lal_kitab_varshphal.py. Order validation requires birth time + coordinates.
ON CONFLICT DO NOTHING; downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "f6c9e2b4d8a1"
down_revision = "e5b8d3a1c7f2"
branch_labels = None
depends_on = None

_PRODUCT = ("lal_kitab_varshphal_2027", "Lal Kitab Varshphal 2027", 99)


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
