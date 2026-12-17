"""add currency to orders (geo pricing: INR or USD per order)

Revision ID: a1d5e9c3b7f2
Revises: f7a1c3e5b9d2
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1d5e9c3b7f2'
down_revision = 'f7a1c3e5b9d2'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('orders', sa.Column('currency', sa.String(length=3), nullable=False, server_default='INR'))


def downgrade():
    op.drop_column('orders', 'currency')
