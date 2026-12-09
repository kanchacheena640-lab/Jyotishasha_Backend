"""Seed the Rs499 Baby Janam Kundali report product (standard_v1 pipeline)

Revision ID: b7d2e4f9c1a3
Revises: a9c4e2f17b36
Create Date: 2026-12-09

Adds ONE report_products row. Uses the main report pipeline (tasks.py,
generator standard_v1) with its own evidence/narrative modules
(modules/payments/baby_kundali_*.py). Order validation requires a valid birth
time, birth coordinates and a birth date within the last 5 years.
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "b7d2e4f9c1a3"
down_revision = "a9c4e2f17b36"
branch_labels = None
depends_on = None

_PRODUCT = ("baby_janam_kundali_report", "Baby Janam Kundali Report", 499)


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
