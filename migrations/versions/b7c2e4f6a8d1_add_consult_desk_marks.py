"""add consult_desk_marks (owner's correct / incorrect marks on the rule-based summary)

Revision ID: b7c2e4f6a8d1
Revises: a1d5e9c3b7f2
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = 'b7c2e4f6a8d1'
down_revision = 'a1d5e9c3b7f2'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'consult_desk_marks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('reading_id', sa.String(length=32), nullable=False),
        sa.Column('area', sa.String(length=20), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('correct', sa.Boolean(), nullable=False),
        sa.Column('strong', sa.Boolean(), nullable=False),
        sa.Column('rules', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('reading_id', 'area', name='uq_consult_desk_marks_reading_area'),
    )


def downgrade():
    op.drop_table('consult_desk_marks')
