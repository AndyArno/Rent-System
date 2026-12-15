from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class BillRowOut(BaseModel):
    bill_id: int | None
    is_persisted: bool
    building_id: int
    building_name: str
    room_id: int
    room_number: str
    floor: int
    sort_order: int
    room_status: str
    lease_id: int | None
    tenant_name: str | None = None
    tenant_phone: str | None = None
    lease_start_date: date | None = None
    is_first_month_lease: bool = False
    year: int
    month: int
    bill_type: str
    water_start_x10: int | None
    water_end_x10: int | None
    water_usage_x10: int
    water_rate_cents: int
    water_fee_cents: int
    water_meter_reset: bool
    elec_start_x10: int | None
    elec_end_x10: int | None
    elec_usage_x10: int
    elec_rate_cents: int
    elec_fee_cents: int
    elec_meter_reset: bool
    rent_cents: int
    fee_items: dict[str, int]
    other_fees_total_cents: int
    adjustment_cents: int
    total_cents: int
    is_paid: bool
    paid_at: datetime | None = None
    version: int | None
    notes: str | None = None
    warnings: list[str] = Field(default_factory=list)


class MonthlySheetOut(BaseModel):
    building_id: int
    building_name: str
    year: int
    month: int
    month_mode: str  # "persisted_history" | "active" | "future_readonly"
    max_persisted_ym: str | None
    enabled_fee_names: list[str]
    display_round_to_yuan: bool
    default_water_rate_cents: int
    default_electricity_rate_cents: int
    water_warn_threshold_x10: int
    elec_warn_threshold_x10: int
    rows: list[BillRowOut]
    checkout_rows: list[BillRowOut]
    exact_total_cents: int
    vacant_clearable_reading_count: int = 0


class ReadingItemIn(BaseModel):
    room_id: int
    water_end_x10: int | None = None
    elec_end_x10: int | None = None
    override_water_start_x10: int | None = None
    override_elec_start_x10: int | None = None
    water_meter_reset: bool | None = None
    elec_meter_reset: bool | None = None
    version: int | None = None
    force_unlock: bool = False
    notes: str | None = None


class BatchReadingsRequest(BaseModel):
    building_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    items: list[ReadingItemIn] = Field(..., min_length=1)


class BatchReadingsResponse(BaseModel):
    updated_count: int
    rows: list[BillRowOut]
    cascade_notices: list[dict[str, Any]] = Field(default_factory=list)


class ClearMonthReadingsRequest(BaseModel):
    building_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)


class ClearMonthReadingsResponse(BaseModel):
    cleared_count: int
    skipped_paid_count: int
    cascade_notices: list[dict[str, Any]] = Field(default_factory=list)


class BillAdjustRequest(BaseModel):
    room_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    bill_id: int | None = None
    rent_cents: int | None = Field(default=None, ge=0)
    fee_items: dict[str, int] | None = None
    adjustment_cents: int | None = None
    notes: str | None = None
    version: int | None = None
    force_unlock: bool = False


class PayStatusRequest(BaseModel):
    room_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    bill_id: int | None = None
    is_paid: bool
    version: int | None = None
    notes: str | None = None


class BatchPayItem(BaseModel):
    room_id: int
    bill_id: int | None = None
    version: int | None = None


class BatchPayStatusRequest(BaseModel):
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    items: list[BatchPayItem] = Field(..., min_length=1)
    is_paid: bool = True


class DashboardSummaryOut(BaseModel):
    year: int
    month: int
    building_id: int | None
    month_mode: str
    total_receivable_cents: int
    total_paid_cents: int
    total_unpaid_cents: int
    paid_count: int
    unpaid_count: int
    total_rooms: int
    occupied_rooms: int
    vacant_rooms: int
    occupancy_rate: float
