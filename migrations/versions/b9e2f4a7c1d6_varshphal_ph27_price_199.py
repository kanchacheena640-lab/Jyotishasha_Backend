"""Lal Kitab Varshphal 2027 + Personalized Horoscope 2027: Rs99 -> Rs199 (data only)

Revision ID: b9e2f4a7c1d6
Revises: a8d4e2c6b9f3
Create Date: 2026-12-14

Changes report_products.price for exactly two rows: lal_kitab_varshphal_2027 and
personalized_horoscope_2027. Every other report keeps its price. Existing orders keep their own
Order.amount_paise snapshot, so paid and pending orders are unaffected.
Guarded: refuses unless both rows exist, each at Rs99 (upgrade) or Rs199 (downgrade).
"""
from alembic import op
import sqlalchemy as sa

revision = "b9e2f4a7c1d6"
down_revision = "a8d4e2c6b9f3"
branch_labels = None
depends_on = None

SLUGS = ("lal_kitab_varshphal_2027", "personalized_horoscope_2027")


def _switch(old_price: int, new_price: int) -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT report_slug, price FROM report_products WHERE report_slug IN :slugs ORDER BY report_slug"
    ).bindparams(sa.bindparam("slugs", expanding=True)), {"slugs": list(SLUGS)}).fetchall()
    if len(rows) != len(SLUGS) or any(int(p) != old_price for _, p in rows):
        raise RuntimeError(f"Refusing price change: expected {list(SLUGS)} each at Rs{old_price}, found {[(s, p) for s, p in rows]}.")
    others_before = conn.execute(sa.text(
        "SELECT report_slug, price FROM report_products WHERE report_slug NOT IN :slugs ORDER BY report_slug"
    ).bindparams(sa.bindparam("slugs", expanding=True)), {"slugs": list(SLUGS)}).fetchall()
    updated = conn.execute(sa.text(
        "UPDATE report_products SET price = :new WHERE report_slug IN :slugs AND price = :old"
    ).bindparams(sa.bindparam("slugs", expanding=True)), {"new": new_price, "slugs": list(SLUGS), "old": old_price}).rowcount
    others_after = conn.execute(sa.text(
        "SELECT report_slug, price FROM report_products WHERE report_slug NOT IN :slugs ORDER BY report_slug"
    ).bindparams(sa.bindparam("slugs", expanding=True)), {"slugs": list(SLUGS)}).fetchall()
    if updated != len(SLUGS) or others_after != others_before:
        raise RuntimeError(f"Price change verification failed (updated {updated}); transaction rolled back.")


def upgrade():
    _switch(99, 199)


def downgrade():
    _switch(199, 99)
