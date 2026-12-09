"""Seed the 3 paid astrologer consultation products (consultation_v1)

Revision ID: c8e3f1a5b2d7
Revises: b7d2e4f9c1a3
Create Date: 2026-12-09

Adds three report_products rows: Shiksha Sharma Rs4999, Acharya Abhinav Dubey
Rs2100, Mohini Bhardwaj Rs2100. They use the shared Razorpay checkout; after
payment modules/consultation/booking.py emails the customer and the admin
(no PDF). ON CONFLICT DO NOTHING; downgrade deletes only these rows.
"""
from alembic import op
import sqlalchemy as sa

revision = "c8e3f1a5b2d7"
down_revision = "b7d2e4f9c1a3"
branch_labels = None
depends_on = None

_PRODUCTS = (
    ("consultation_shiksha_sharma", "Consultation with Shiksha Sharma", 4999),
    ("consultation_abhinav_dubey", "Consultation with Acharya Abhinav Dubey", 2100),
    ("consultation_mohini_bhardwaj", "Consultation with Mohini Bhardwaj", 2100),
)


def upgrade():
    bind = op.get_bind()
    for slug, name, price in _PRODUCTS:
        bind.execute(sa.text(
            "INSERT INTO report_products (report_slug, name, price, currency, active, generator, "
            "prompt_template_id, delivery_type) VALUES (:slug, :name, :price, 'INR', true, 'consultation_v1', "
            ":slug, 'EMAIL_BOOKING') ON CONFLICT (report_slug) DO NOTHING"
        ), {"slug": slug, "name": name, "price": price})


def downgrade():
    op.get_bind().execute(sa.text("DELETE FROM report_products WHERE report_slug IN :slugs").bindparams(
        sa.bindparam("slugs", expanding=True)), {"slugs": [p[0] for p in _PRODUCTS]})
