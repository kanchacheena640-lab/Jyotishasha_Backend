"""Ask Now idempotent questions -- asknow_requests table.

One row per (user_id, request_id) the app sends with an Ask Now question,
so a retry after a client-side timeout replays the stored answer instead
of charging the free question / pack token again. See
modules/services/asknow_request_service.py.

Additive only: a new table, no existing table or row is touched. Guarded
like c7d2f5a9e1b3 so a table already made by create_all() is left alone.

Revision ID: e5b1c8d4a2f7
Revises: d7a3c9e1f2b4
"""
from alembic import op
import sqlalchemy as sa

revision = "e5b1c8d4a2f7"
down_revision = "d7a3c9e1f2b4"
branch_labels = None
depends_on = None

_TABLE = "asknow_requests"


def upgrade():
    bind = op.get_bind()
    if sa.inspect(bind).has_table(_TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "user_id", "request_id", name="uq_asknow_requests_user_request"
        ),
    )
    op.create_index("ix_asknow_requests_user_id", _TABLE, ["user_id"])


def downgrade():
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    op.drop_index("ix_asknow_requests_user_id", table_name=_TABLE)
    op.drop_table(_TABLE)
