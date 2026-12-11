"""Add tenants_json column to leases for multi-occupant support.

Revision ID: 0003_lease_tenants_json
Revises: 0002_core_property_lease_bill
Create Date: 2026-12-11 01:36:00
"""
from __future__ import annotations

import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_lease_tenants_json"
down_revision: Union[str, None] = "0002_core_property_lease_bill"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "leases",
        sa.Column("tenants_json", sa.Text(), nullable=False, server_default="[]"),
    )

    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, tenant_name, tenant_phone, tenant_id_card FROM leases")
    ).fetchall()
    for lease_id, t_name, t_phone, t_id in rows:
        name = (t_name or "").strip()
        phone = (t_phone or "").strip()
        id_card = (t_id or "").strip()
        if name or phone or id_card:
            payload = json.dumps(
                [{"uid": "t1", "name": name, "phone": phone, "id_card": id_card}],
                ensure_ascii=False,
            )
            conn.execute(
                sa.text("UPDATE leases SET tenants_json = :tj WHERE id = :id"),
                {"tj": payload, "id": lease_id},
            )


def downgrade() -> None:
    with op.batch_alter_table("leases") as batch_op:
        batch_op.drop_column("tenants_json")
