"""Create buildings, rooms, leases, and bills tables with ON DELETE RESTRICT.

Revision ID: 0002_core_property_lease_bill
Revises: 0001_auth_audit_settings
Create Date: 2026-12-10 22:20:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_core_property_lease_bill"
down_revision: Union[str, None] = "0001_auth_audit_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "buildings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("default_water_rate_cents", sa.Integer(), nullable=False, server_default="500"),
        sa.Column("default_electricity_rate_cents", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("enabled_fee_names_json", sa.Text(), nullable=False, server_default='["卫生费","网络费","电梯费"]'),
        sa.Column("display_round_to_yuan", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("archived_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_buildings"),
        sa.UniqueConstraint("name", name="uq_buildings_name"),
    )

    op.create_table(
        "rooms",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("building_id", sa.Integer(), nullable=False),
        sa.Column("room_number", sa.String(length=32), nullable=False),
        sa.Column("floor", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="vacant"),
        sa.Column("water_rate_cents", sa.Integer(), nullable=True),
        sa.Column("electricity_rate_cents", sa.Integer(), nullable=True),
        sa.Column("last_water_reading_x10", sa.Integer(), nullable=True),
        sa.Column("last_electricity_reading_x10", sa.Integer(), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("archived_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["building_id"],
            ["buildings.id"],
            name="fk_rooms_building_id_buildings",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rooms"),
        sa.UniqueConstraint("building_id", "room_number", name="uq_rooms_building_room_number"),
    )
    op.create_index("ix_rooms_building_id", "rooms", ["building_id"])

    op.create_table(
        "leases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=False),
        sa.Column("tenant_name", sa.String(length=64), nullable=True),
        sa.Column("tenant_phone", sa.String(length=32), nullable=True),
        sa.Column("tenant_id_card", sa.String(length=64), nullable=True),
        sa.Column("rent_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deposit_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fixed_fees_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("initial_water_reading_x10", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("initial_elec_reading_x10", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["rooms.id"],
            name="fk_leases_room_id_rooms",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_leases"),
    )
    op.create_index("ix_leases_room_id", "leases", ["room_id"])
    op.create_index(
        "idx_leases_active_room",
        "leases",
        ["room_id"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
    )

    op.create_table(
        "bills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("building_id", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=False),
        sa.Column("lease_id", sa.Integer(), nullable=True),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("bill_type", sa.String(length=24), nullable=False, server_default="monthly"),
        sa.Column("water_start_x10", sa.Integer(), nullable=True),
        sa.Column("water_end_x10", sa.Integer(), nullable=True),
        sa.Column("water_usage_x10", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("water_rate_cents", sa.Integer(), nullable=False, server_default="500"),
        sa.Column("water_fee_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("water_meter_reset", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("elec_start_x10", sa.Integer(), nullable=True),
        sa.Column("elec_end_x10", sa.Integer(), nullable=True),
        sa.Column("elec_usage_x10", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("elec_rate_cents", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("elec_fee_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("elec_meter_reset", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("rent_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fee_items_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("other_fees_total_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("adjustment_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_paid", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("paid_by_user_id", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["building_id"],
            ["buildings.id"],
            name="fk_bills_building_id_buildings",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["rooms.id"],
            name="fk_bills_room_id_rooms",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["lease_id"],
            ["leases.id"],
            name="fk_bills_lease_id_leases",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["paid_by_user_id"],
            ["users.id"],
            name="fk_bills_paid_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bills"),
    )
    op.create_index("ix_bills_building_ym", "bills", ["building_id", "year", "month"])
    op.create_index("ix_bills_room_ym", "bills", ["room_id", "year", "month"])
    op.create_index(
        "idx_bills_monthly_room_ym",
        "bills",
        ["room_id", "year", "month"],
        unique=True,
        sqlite_where=sa.text("bill_type = 'monthly'"),
    )


def downgrade() -> None:
    op.drop_index("idx_bills_monthly_room_ym", table_name="bills")
    op.drop_index("ix_bills_room_ym", table_name="bills")
    op.drop_index("ix_bills_building_ym", table_name="bills")
    op.drop_table("bills")
    op.drop_index("idx_leases_active_room", table_name="leases")
    op.drop_index("ix_leases_room_id", table_name="leases")
    op.drop_table("leases")
    op.drop_index("ix_rooms_building_id", table_name="rooms")
    op.drop_table("rooms")
    op.drop_table("buildings")
