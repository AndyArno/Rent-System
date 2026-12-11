from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class BuildingCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    default_water_rate_cents: int = Field(default=500, ge=0)
    default_electricity_rate_cents: int = Field(default=120, ge=0)
    enabled_fee_names: list[str] = Field(default_factory=lambda: ["卫生费", "网络费", "电梯费"])
    display_round_to_yuan: bool = True
    notes: str | None = None


class BuildingUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    default_water_rate_cents: int | None = Field(default=None, ge=0)
    default_electricity_rate_cents: int | None = Field(default=None, ge=0)
    enabled_fee_names: list[str] | None = None
    display_round_to_yuan: bool | None = None
    notes: str | None = None
    sync_current_month_unpaid: bool = True
    sync_year: int | None = Field(default=None, ge=2000, le=2100)
    sync_month: int | None = Field(default=None, ge=1, le=12)


class ArchiveToggleRequest(BaseModel):
    is_archived: bool


class BuildingReorderRequest(BaseModel):
    building_ids: list[int] = Field(..., min_length=1)


class BuildingOut(BaseModel):
    id: int
    name: str
    default_water_rate_cents: int
    default_electricity_rate_cents: int
    enabled_fee_names: list[str]
    display_round_to_yuan: bool
    sort_order: int = 0
    is_archived: bool
    archived_at: datetime | None
    notes: str | None
    room_count: int = 0
    occupied_count: int = 0
    synced_unpaid_bills_count: int = 0


class TenantIn(BaseModel):
    uid: str | None = None
    name: str | None = None
    phone: str | None = None
    id_card: str | None = None


class TenantOut(BaseModel):
    uid: str
    name: str = ""
    phone: str = ""
    id_card_masked: str | None = None
    has_id_card: bool = False


class LeaseSummaryOut(BaseModel):
    id: int
    room_id: int
    tenant_name: str | None
    tenant_phone: str | None
    tenant_id_card_masked: str | None
    has_id_card: bool = False
    tenants: list[TenantOut] = Field(default_factory=list)
    rent_cents: int
    deposit_cents: int
    fixed_fees: dict[str, int]
    initial_water_reading_x10: int
    initial_elec_reading_x10: int
    start_date: date
    end_date: date | None
    is_active: bool
    version: int
    notes: str | None


class RoomOut(BaseModel):
    id: int
    building_id: int
    room_number: str
    floor: int
    sort_order: int
    status: str
    water_rate_cents: int | None
    electricity_rate_cents: int | None
    effective_water_rate_cents: int
    effective_electricity_rate_cents: int
    last_water_reading_x10: int | None
    last_electricity_reading_x10: int | None
    is_archived: bool
    archived_at: datetime | None
    notes: str | None
    active_lease: LeaseSummaryOut | None = None


class RoomCreateRequest(BaseModel):
    room_number: str = Field(..., min_length=1, max_length=32)
    floor: int | None = None
    sort_order: int | None = None
    water_rate_cents: int | None = Field(default=None, ge=0)
    electricity_rate_cents: int | None = Field(default=None, ge=0)
    last_water_reading_x10: int | None = Field(default=None, ge=0)
    last_electricity_reading_x10: int | None = Field(default=None, ge=0)
    notes: str | None = None


class RoomUpdateRequest(BaseModel):
    room_number: str | None = Field(default=None, min_length=1, max_length=32)
    floor: int | None = None
    sort_order: int | None = None
    water_rate_cents: int | None = Field(default=None, ge=0)
    clear_water_rate_override: bool = False
    electricity_rate_cents: int | None = Field(default=None, ge=0)
    clear_electricity_rate_override: bool = False
    last_water_reading_x10: int | None = Field(default=None, ge=0)
    last_electricity_reading_x10: int | None = Field(default=None, ge=0)
    notes: str | None = None


class RoomBatchCreateRequest(BaseModel):
    building_id: int
    room_numbers: list[str] = Field(..., min_length=1)


class RoomBatchCreateOut(BaseModel):
    created_count: int
    skipped_room_numbers: list[str]
    rooms: list[RoomOut]


class CheckInRequest(BaseModel):
    room_id: int
    tenant_name: str | None = None
    tenant_phone: str | None = None
    tenant_id_card: str | None = None
    tenants: list[TenantIn] | None = None
    rent_cents: int = Field(..., ge=0)
    deposit_cents: int = Field(default=0, ge=0)
    fixed_fees: dict[str, int] = Field(default_factory=dict)
    initial_water_reading_x10: int = Field(..., ge=0)
    initial_elec_reading_x10: int = Field(..., ge=0)
    start_date: date
    notes: str | None = None


class LeaseUpdateRequest(BaseModel):
    version: int = Field(..., ge=1)
    tenant_name: str | None = None
    tenant_phone: str | None = None
    tenant_id_card: str | None = None
    tenants: list[TenantIn] | None = None
    rent_cents: int | None = Field(default=None, ge=0)
    deposit_cents: int | None = Field(default=None, ge=0)
    fixed_fees: dict[str, int] | None = None
    initial_water_reading_x10: int | None = Field(default=None, ge=0)
    initial_elec_reading_x10: int | None = Field(default=None, ge=0)
    start_date: date | None = None
    notes: str | None = None
    sync_unpaid_bills: bool = False


class CheckOutRequest(BaseModel):
    end_date: date
    final_water_reading_x10: int = Field(..., ge=0)
    final_elec_reading_x10: int = Field(..., ge=0)
    water_start_x10: int | None = Field(default=None, ge=0)
    elec_start_x10: int | None = Field(default=None, ge=0)
    rent_cents: int = Field(default=0, ge=0)
    fee_items: dict[str, int] = Field(default_factory=dict)
    adjustment_cents: int = 0
    is_paid: bool = True
    notes: str | None = None


class BillBriefOut(BaseModel):
    id: int
    year: int
    month: int
    bill_type: str
    water_start_x10: int | None
    water_end_x10: int | None
    water_usage_x10: int
    water_fee_cents: int
    elec_start_x10: int | None
    elec_end_x10: int | None
    elec_usage_x10: int
    elec_fee_cents: int
    rent_cents: int
    other_fees_total_cents: int
    adjustment_cents: int
    total_cents: int
    is_paid: bool
    notes: str | None


class RoomHistoryOut(BaseModel):
    room: RoomOut
    bills: list[BillBriefOut]
    recent_logs: list[dict[str, Any]]
