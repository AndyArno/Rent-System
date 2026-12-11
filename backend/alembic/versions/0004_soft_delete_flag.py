"""Add soft-delete flags to buildings/rooms and sort_order to buildings.

Revision ID: 0004_soft_delete_flag
Revises: 0003_lease_tenants_json
Create Date: 2026-12-11 03:45:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_soft_delete_flag"
down_revision: Union[str, None] = "0003_lease_tenants_json"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "buildings",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "buildings",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "buildings",
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "rooms",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "rooms",
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )

    conn = op.get_bind()
    conn.execute(sa.text("UPDATE buildings SET sort_order = id WHERE sort_order = 0"))


def downgrade() -> None:
    with op.batch_alter_table("rooms") as batch_op:
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("is_deleted")
    with op.batch_alter_table("buildings") as batch_op:
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("is_deleted")
        batch_op.drop_column("sort_order")
