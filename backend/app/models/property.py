from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.auth import utcnow


class Building(Base):
    __tablename__ = "buildings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    default_water_rate_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    default_electricity_rate_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    enabled_fee_names_json: Mapped[str] = mapped_column(
        Text, nullable=False, default='["卫生费","网络费","电梯费"]'
    )
    display_round_to_yuan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    rooms: Mapped[list["Room"]] = relationship(
        "Room", back_populates="building", passive_deletes="all"
    )


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    building_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("buildings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    room_number: Mapped[str] = mapped_column(String(32), nullable=False)
    floor: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="vacant")
    water_rate_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    electricity_rate_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_water_reading_x10: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_electricity_reading_x10: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    building: Mapped["Building"] = relationship("Building", back_populates="rooms")
    leases: Mapped[list["Lease"]] = relationship(
        "Lease", back_populates="room", passive_deletes="all"
    )

    __table_args__ = (
        UniqueConstraint("building_id", "room_number", name="uq_rooms_building_room_number"),
    )


class Lease(Base):
    __tablename__ = "leases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tenant_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tenant_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tenant_id_card: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tenants_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    rent_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deposit_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fixed_fees_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    initial_water_reading_x10: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    initial_elec_reading_x10: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    room: Mapped["Room"] = relationship("Room", back_populates="leases")

    __table_args__ = (
        Index(
            "idx_leases_active_room",
            "room_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )


class Bill(Base):
    __tablename__ = "bills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    building_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("buildings.id", ondelete="RESTRICT"), nullable=False
    )
    room_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False
    )
    lease_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("leases.id", ondelete="RESTRICT"), nullable=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    bill_type: Mapped[str] = mapped_column(String(24), nullable=False, default="monthly")

    water_start_x10: Mapped[int | None] = mapped_column(Integer, nullable=True)
    water_end_x10: Mapped[int | None] = mapped_column(Integer, nullable=True)
    water_usage_x10: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    water_rate_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    water_fee_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    water_meter_reset: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    elec_start_x10: Mapped[int | None] = mapped_column(Integer, nullable=True)
    elec_end_x10: Mapped[int | None] = mapped_column(Integer, nullable=True)
    elec_usage_x10: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    elec_rate_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    elec_fee_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    elec_meter_reset: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    rent_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fee_items_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    other_fees_total_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    adjustment_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    is_paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paid_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_bills_building_ym", "building_id", "year", "month"),
        Index("ix_bills_room_ym", "room_id", "year", "month"),
        Index(
            "idx_bills_monthly_room_ym",
            "room_id",
            "year",
            "month",
            unique=True,
            sqlite_where=text("bill_type = 'monthly'"),
        ),
    )
