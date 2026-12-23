"""Seed the Rs99 Mahadasha-Antardasha phase report product

Revision ID: c5d9f2a7e1b4
Revises: a1d5e9c3b7f2
Create Date: 2026-12-24

Adds ONE report_products row (generator standard_v1, routed in tasks.py by slug to
modules/dasha_phase/report.py: deterministic PDF from the buyer's chart, no AI).
ON CONFLICT DO NOTHING (same idiom as the earlier seeds); downgrade deletes only this row.
"""
from alembic import op
import sqlalchemy as sa

revision = "c5d9f2a7e1b4"
down_revision = "a1d5e9c3b7f2"
branch_labels = None
depends_on = None

_PRODUCT = ("dasha_phase_report", "Mahadasha-Antardasha Phase Report", 99)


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
