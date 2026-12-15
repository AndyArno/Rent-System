from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.services.settings_service import (
    DEFAULT_ELEC_WARN_X10,
    DEFAULT_WATER_WARN_X10,
    get_setting_map,
)
from app.core.formatting import format_reading_x10
from app.models.auth import User, utcnow
from app.models.property import Bill, Building, Lease, Room
from app.schemas.billing import (
    BatchPayStatusRequest,
    BatchReadingsRequest,
    BatchReadingsResponse,
    BillAdjustRequest,
    BillRowOut,
    ClearMonthReadingsRequest,
    ClearMonthReadingsResponse,
    DashboardSummaryOut,
    MonthlySheetOut,
    PayStatusRequest,
)
from app.services.audit_service import record_audit
from app.services.billing_engine import (
    effective_elec_rate_cents,
    effective_water_rate_cents,
    parse_json_dict,
    parse_json_list,
    recalculate_bill_fields,
    serialize_fee_items,
)


def get_today() -> date:
    """Wrapper over date.today() so unit tests can monkeypatch deterministically."""
    return date.today()


def add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def ym_tuple(year: int, month: int) -> tuple[int, int]:
    return (year, month)


def get_max_persisted_ym(db: Session, building_id: int) -> tuple[int, int] | None:
    row = db.execute(
        select(Bill.year, Bill.month)
        .where(Bill.building_id == building_id, Bill.bill_type == "monthly")
        .order_by(Bill.year.desc(), Bill.month.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    return (int(row[0]), int(row[1]))


def classify_month_mode(
    db: Session, building_id: int, year: int, month: int
) -> tuple[str, tuple[int, int] | None]:
    """Classify (year, month) into persisted_history / active / future_readonly."""
    today = get_today()
    max_allowed_future = add_months(today.year, today.month, 1)
    max_persisted = get_max_persisted_ym(db, building_id)

    target = (year, month)
    if target > max_allowed_future:
        return "future_readonly", max_persisted
    if max_persisted is not None and target <= max_persisted:
        return "persisted_history", max_persisted
    return "active", max_persisted


def _get_warn_thresholds(db: Session) -> tuple[int, int]:
    kv = get_setting_map(db)
    w = int(kv.get("water_usage_warn_threshold_x10") or DEFAULT_WATER_WARN_X10)
    e = int(kv.get("elec_usage_warn_threshold_x10") or DEFAULT_ELEC_WARN_X10)
    return w, e


def _compute_row_warnings(
    water_start_x10: int | None,
    water_end_x10: int | None,
    elec_start_x10: int | None,
    elec_end_x10: int | None,
    water_warn: int,
    elec_warn: int,
) -> list[str]:
    warns: list[str] = []
    if water_start_x10 is not None and water_end_x10 is not None:
        wu = water_end_x10 - water_start_x10
        if wu < 0:
            warns.append("水表读数小于上月，请核对或解锁换表")
        elif wu > water_warn:
            warns.append(f"本月用水 {wu/10:g} 吨超过预警阈值")
    if elec_start_x10 is not None and elec_end_x10 is not None:
        eu = elec_end_x10 - elec_start_x10
        if eu < 0:
            warns.append("电表读数小于上月，请核对或解锁换表")
        elif eu > elec_warn:
            warns.append(f"本月用电 {eu/10:g} 度超过预警阈值")
    return warns


def _is_first_month_for_lease(lease: Lease | None, year: int, month: int) -> bool:
    if lease is None:
        return False
    py, pm = add_months(year, month, -1)
    return lease.start_date.year == py and lease.start_date.month == pm and lease.start_date.day > 1


def _resolve_start_readings_for_lease(
    db: Session, room: Room, lease: Lease | None, year: int, month: int
) -> tuple[int | None, int | None]:
    """Find starting water/elec readings for (room, year, month) prior to that month."""
    before_cond = or_(
        Bill.year < year,
        and_(Bill.year == year, Bill.month < month),
    )

    if lease is not None:
        prev_w = db.scalar(
            select(Bill.water_end_x10)
            .where(Bill.lease_id == lease.id, Bill.water_end_x10.is_not(None), before_cond)
            .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
            .limit(1)
        )
        prev_e = db.scalar(
            select(Bill.elec_end_x10)
            .where(Bill.lease_id == lease.id, Bill.elec_end_x10.is_not(None), before_cond)
            .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
            .limit(1)
        )
        w_start = int(prev_w) if prev_w is not None else int(lease.initial_water_reading_x10)
        e_start = int(prev_e) if prev_e is not None else int(lease.initial_elec_reading_x10)
        return w_start, e_start

    # Vacant room fallback: previous room reading
    prev_w = db.scalar(
        select(Bill.water_end_x10)
        .where(Bill.room_id == room.id, Bill.water_end_x10.is_not(None), before_cond)
        .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
        .limit(1)
    )
    prev_e = db.scalar(
        select(Bill.elec_end_x10)
        .where(Bill.room_id == room.id, Bill.elec_end_x10.is_not(None), before_cond)
        .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
        .limit(1)
    )
    return (
        int(prev_w) if prev_w is not None else room.last_water_reading_x10,
        int(prev_e) if prev_e is not None else room.last_electricity_reading_x10,
    )


def _bill_to_row_out(
    building: Building,
    room: Room,
    bill: Bill,
    lease: Lease | None,
    water_warn: int,
    elec_warn: int,
) -> BillRowOut:
    return BillRowOut(
        bill_id=bill.id,
        is_persisted=True,
        building_id=building.id,
        building_name=building.name,
        room_id=room.id,
        room_number=room.room_number,
        floor=room.floor,
        sort_order=room.sort_order,
        room_status=room.status,
        lease_id=bill.lease_id,
        tenant_name=lease.tenant_name if lease else None,
        tenant_phone=lease.tenant_phone if lease else None,
        lease_start_date=lease.start_date if lease else None,
        is_first_month_lease=_is_first_month_for_lease(lease, bill.year, bill.month),
        year=bill.year,
        month=bill.month,
        bill_type=bill.bill_type,
        water_start_x10=bill.water_start_x10,
        water_end_x10=bill.water_end_x10,
        water_usage_x10=bill.water_usage_x10,
        water_rate_cents=bill.water_rate_cents,
        water_fee_cents=bill.water_fee_cents,
        water_meter_reset=bill.water_meter_reset,
        elec_start_x10=bill.elec_start_x10,
        elec_end_x10=bill.elec_end_x10,
        elec_usage_x10=bill.elec_usage_x10,
        elec_rate_cents=bill.elec_rate_cents,
        elec_fee_cents=bill.elec_fee_cents,
        elec_meter_reset=bill.elec_meter_reset,
        rent_cents=bill.rent_cents,
        fee_items=parse_json_dict(bill.fee_items_json),
        other_fees_total_cents=bill.other_fees_total_cents,
        adjustment_cents=bill.adjustment_cents,
        total_cents=bill.total_cents,
        is_paid=bill.is_paid,
        paid_at=bill.paid_at,
        version=bill.version,
        notes=bill.notes,
        warnings=_compute_row_warnings(
            bill.water_start_x10,
            bill.water_end_x10,
            bill.elec_start_x10,
            bill.elec_end_x10,
            water_warn,
            elec_warn,
        ),
    )


def _derive_virtual_row(
    db: Session,
    building: Building,
    room: Room,
    lease: Lease | None,
    year: int,
    month: int,
) -> BillRowOut:
    w_start, e_start = _resolve_start_readings_for_lease(db, room, lease, year, month)
    w_rate = effective_water_rate_cents(building, room)
    e_rate = effective_elec_rate_cents(building, room)

    if lease is not None:
        fees = parse_json_dict(lease.fixed_fees_json)
        other_total = sum(fees.values())
        rent = int(lease.rent_cents)
        bill_type = "monthly"
        total = rent + other_total
    else:
        fees = {}
        other_total = 0
        rent = 0
        bill_type = "vacant_record"
        total = 0

    return BillRowOut(
        bill_id=None,
        is_persisted=False,
        building_id=building.id,
        building_name=building.name,
        room_id=room.id,
        room_number=room.room_number,
        floor=room.floor,
        sort_order=room.sort_order,
        room_status=room.status,
        lease_id=lease.id if lease else None,
        tenant_name=lease.tenant_name if lease else None,
        tenant_phone=lease.tenant_phone if lease else None,
        lease_start_date=lease.start_date if lease else None,
        is_first_month_lease=_is_first_month_for_lease(lease, year, month),
        year=year,
        month=month,
        bill_type=bill_type,
        water_start_x10=w_start,
        water_end_x10=None,
        water_usage_x10=0,
        water_rate_cents=w_rate,
        water_fee_cents=0,
        water_meter_reset=False,
        elec_start_x10=e_start,
        elec_end_x10=None,
        elec_usage_x10=0,
        elec_rate_cents=e_rate,
        elec_fee_cents=0,
        elec_meter_reset=False,
        rent_cents=rent,
        fee_items=fees,
        other_fees_total_cents=other_total,
        adjustment_cents=0,
        total_cents=total,
        is_paid=False,
        paid_at=None,
        version=None,
        notes=None,
        warnings=[],
    )


def get_monthly_sheet(
    db: Session,
    building_id: int,
    year: int,
    month: int,
    *,
    include_vacant: bool = True,
) -> MonthlySheetOut:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    month_mode, max_persisted = classify_month_mode(db, building_id, year, month)
    water_warn, elec_warn = _get_warn_thresholds(db)
    cutoff_date = date(year, month, 1)

    rooms = db.scalars(
        select(Room)
        .where(Room.building_id == building_id)
        .order_by(Room.sort_order.asc(), Room.id.asc())
    ).all()
    room_map = {r.id: r for r in rooms}

    persisted_bills = db.scalars(
        select(Bill).where(
            Bill.building_id == building_id,
            Bill.year == year,
            Bill.month == month,
        )
    ).all()

    lease_ids = {b.lease_id for b in persisted_bills if b.lease_id is not None}
    active_leases_list = db.scalars(
        select(Lease).where(
            Lease.room_id.in_([r.id for r in rooms]) if rooms else False,
            Lease.is_active.is_(True),
        )
    ).all() if rooms else []
    active_lease_by_room = {le.room_id: le for le in active_leases_list}
    lease_ids.update(le.id for le in active_leases_list)

    lease_map: dict[int, Lease] = {}
    if lease_ids:
        for le in db.scalars(select(Lease).where(Lease.id.in_(lease_ids))).all():
            lease_map[le.id] = le

    monthly_bill_by_room: dict[int, Bill] = {}
    vacant_bill_by_room: dict[int, Bill] = {}
    checkout_bills: list[Bill] = []
    for b in persisted_bills:
        if b.bill_type == "monthly":
            monthly_bill_by_room[b.room_id] = b
        elif b.bill_type == "vacant_record":
            vacant_bill_by_room[b.room_id] = b
        elif b.bill_type == "checkout":
            checkout_bills.append(b)

    rows_out: list[BillRowOut] = []
    for room in rooms:
        mb = monthly_bill_by_room.get(room.id)
        vb = vacant_bill_by_room.get(room.id)

        if mb is not None:
            le = lease_map.get(mb.lease_id) if mb.lease_id else None
            rows_out.append(_bill_to_row_out(building, room, mb, le, water_warn, elec_warn))
            continue

        if month_mode == "persisted_history":
            if vb is not None:
                if include_vacant:
                    rows_out.append(_bill_to_row_out(building, room, vb, None, water_warn, elec_warn))
            elif include_vacant and not room.is_archived:
                # Show empty historical placeholder row only if caller explicitly wants all rooms
                rows_out.append(
                    BillRowOut(
                        bill_id=None,
                        is_persisted=False,
                        building_id=building.id,
                        building_name=building.name,
                        room_id=room.id,
                        room_number=room.room_number,
                        floor=room.floor,
                        sort_order=room.sort_order,
                        room_status="vacant",
                        lease_id=None,
                        year=year,
                        month=month,
                        bill_type="vacant_record",
                        water_start_x10=None,
                        water_end_x10=None,
                        water_usage_x10=0,
                        water_rate_cents=effective_water_rate_cents(building, room),
                        water_fee_cents=0,
                        water_meter_reset=False,
                        elec_start_x10=None,
                        elec_end_x10=None,
                        elec_usage_x10=0,
                        elec_rate_cents=effective_elec_rate_cents(building, room),
                        elec_fee_cents=0,
                        elec_meter_reset=False,
                        rent_cents=0,
                        fee_items={},
                        other_fees_total_cents=0,
                        adjustment_cents=0,
                        total_cents=0,
                        is_paid=False,
                        version=None,
                    )
                )
            continue

        # active or future_readonly: derive from eligible active lease (start_date < YYYY-MM-01)
        if room.is_archived:
            continue
        active_le = active_lease_by_room.get(room.id)
        eligible_lease = active_le if (active_le is not None and active_le.start_date < cutoff_date) else None

        if eligible_lease is not None:
            rows_out.append(_derive_virtual_row(db, building, room, eligible_lease, year, month))
        elif vb is not None:
            if include_vacant:
                rows_out.append(_bill_to_row_out(building, room, vb, None, water_warn, elec_warn))
        elif include_vacant:
            rows_out.append(_derive_virtual_row(db, building, room, None, year, month))

    checkout_out: list[BillRowOut] = []
    for cb in sorted(checkout_bills, key=lambda x: (room_map[x.room_id].sort_order if x.room_id in room_map else 0, x.id)):
        rm = room_map.get(cb.room_id)
        if rm is None:
            continue
        le = lease_map.get(cb.lease_id) if cb.lease_id else None
        checkout_out.append(_bill_to_row_out(building, rm, cb, le, water_warn, elec_warn))

    exact_total = sum(r.total_cents for r in rows_out if r.bill_type == "monthly") + sum(
        c.total_cents for c in checkout_out
    )
    vacant_clearable_count = sum(
        1
        for b in vacant_bill_by_room.values()
        if (not b.is_paid) and (b.water_end_x10 is not None or b.elec_end_x10 is not None)
    )

    return MonthlySheetOut(
        building_id=building.id,
        building_name=building.name,
        year=year,
        month=month,
        month_mode=month_mode,
        max_persisted_ym=f"{max_persisted[0]}.{max_persisted[1]}" if max_persisted else None,
        enabled_fee_names=parse_json_list(building.enabled_fee_names_json),
        display_round_to_yuan=building.display_round_to_yuan,
        default_water_rate_cents=building.default_water_rate_cents,
        default_electricity_rate_cents=building.default_electricity_rate_cents,
        water_warn_threshold_x10=water_warn,
        elec_warn_threshold_x10=elec_warn,
        rows=rows_out,
        checkout_rows=checkout_out,
        exact_total_cents=exact_total,
        vacant_clearable_reading_count=vacant_clearable_count,
    )


def _assert_writable_month(db: Session, building_id: int, year: int, month: int) -> str:
    month_mode, _ = classify_month_mode(db, building_id, year, month)
    if month_mode == "future_readonly":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "FUTURE_MONTH_READONLY",
                "detail": f"{year}.{month} 属于远期未来月份，仅支持只读预览，禁止写入落库",
            },
        )
    return month_mode


def ensure_month_snapshotted(
    db: Session,
    building: Building,
    year: int,
    month: int,
) -> dict[int, Bill]:
    """Ensure all eligible occupied rooms in (building, year, month) are snapshotted once on first write."""
    existing_monthly = db.scalars(
        select(Bill).where(
            Bill.building_id == building.id,
            Bill.year == year,
            Bill.month == month,
            Bill.bill_type == "monthly",
        )
    ).all()
    by_room = {b.room_id: b for b in existing_monthly}

    if existing_monthly:
        return by_room

    # First write in this building-month: snapshot all eligible active leases in one transaction
    cutoff_date = date(year, month, 1)
    rooms = db.scalars(
        select(Room)
        .where(Room.building_id == building.id, Room.is_archived.is_(False))
        .order_by(Room.sort_order.asc(), Room.id.asc())
    ).all()
    if not rooms:
        return by_room

    active_leases = db.scalars(
        select(Lease).where(
            Lease.room_id.in_([r.id for r in rooms]),
            Lease.is_active.is_(True),
            Lease.start_date < cutoff_date,
        )
    ).all()
    lease_by_room = {le.room_id: le for le in active_leases}

    for room in rooms:
        le = lease_by_room.get(room.id)
        if le is None:
            continue
        w_start, e_start = _resolve_start_readings_for_lease(db, room, le, year, month)
        bill = Bill(
            building_id=building.id,
            room_id=room.id,
            lease_id=le.id,
            year=year,
            month=month,
            bill_type="monthly",
            water_start_x10=w_start,
            water_end_x10=None,
            water_rate_cents=effective_water_rate_cents(building, room),
            water_meter_reset=False,
            elec_start_x10=e_start,
            elec_end_x10=None,
            elec_rate_cents=effective_elec_rate_cents(building, room),
            elec_meter_reset=False,
            rent_cents=le.rent_cents,
            fee_items_json=le.fixed_fees_json,
            adjustment_cents=0,
            is_paid=False,
            version=1,
        )
        recalculate_bill_fields(bill)
        db.add(bill)
        by_room[room.id] = bill

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CONCURRENT_FIRST_WRITE", "detail": "其他家庭成员正在同时保存本月账单，请刷新页面后重试"},
        ) from exc

    return by_room


def _get_or_create_target_bill(
    db: Session,
    building: Building,
    room: Room,
    year: int,
    month: int,
    *,
    bill_id: int | None = None,
    allow_vacant_create: bool = False,
) -> Bill:
    if bill_id is not None:
        bill = db.get(Bill, bill_id)
        if bill is None or bill.room_id != room.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "BILL_NOT_FOUND", "detail": "账单记录不存在"},
            )
        return bill

    month_mode = _assert_writable_month(db, building.id, year, month)

    if month_mode == "active":
        snap_map = ensure_month_snapshotted(db, building, year, month)
        if room.id in snap_map:
            return snap_map[room.id]

    existing = db.scalar(
        select(Bill).where(
            Bill.room_id == room.id,
            Bill.year == year,
            Bill.month == month,
            Bill.bill_type == "monthly",
        )
    )
    if existing is not None:
        return existing

    # Check if this room has an eligible active lease not yet snapshotted (e.g. checked in after initial snapshot)
    cutoff_date = date(year, month, 1)
    active_le = db.scalar(
        select(Lease).where(
            Lease.room_id == room.id,
            Lease.is_active.is_(True),
            Lease.start_date < cutoff_date,
        )
    )
    if active_le is not None and month_mode == "active":
        w_start, e_start = _resolve_start_readings_for_lease(db, room, active_le, year, month)
        bill = Bill(
            building_id=building.id,
            room_id=room.id,
            lease_id=active_le.id,
            year=year,
            month=month,
            bill_type="monthly",
            water_start_x10=w_start,
            water_end_x10=None,
            water_rate_cents=effective_water_rate_cents(building, room),
            elec_start_x10=e_start,
            elec_end_x10=None,
            elec_rate_cents=effective_elec_rate_cents(building, room),
            rent_cents=active_le.rent_cents,
            fee_items_json=active_le.fixed_fees_json,
            adjustment_cents=0,
            is_paid=False,
            version=1,
        )
        recalculate_bill_fields(bill)
        db.add(bill)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "CONCURRENT_FIRST_WRITE", "detail": "该房记录已被同时创建，请刷新重试"},
            ) from exc
        return bill

    if allow_vacant_create:
        existing_vac = db.scalar(
            select(Bill).where(
                Bill.room_id == room.id,
                Bill.year == year,
                Bill.month == month,
                Bill.bill_type == "vacant_record",
            )
        )
        if existing_vac is not None:
            return existing_vac
        w_start, e_start = _resolve_start_readings_for_lease(db, room, None, year, month)
        vac = Bill(
            building_id=building.id,
            room_id=room.id,
            lease_id=None,
            year=year,
            month=month,
            bill_type="vacant_record",
            water_start_x10=w_start,
            water_end_x10=None,
            water_rate_cents=effective_water_rate_cents(building, room),
            elec_start_x10=e_start,
            elec_end_x10=None,
            elec_rate_cents=effective_elec_rate_cents(building, room),
            rent_cents=0,
            fee_items_json="{}",
            adjustment_cents=0,
            is_paid=False,
            version=1,
        )
        recalculate_bill_fields(vac)
        db.add(vac)
        db.flush()
        return vac

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={"code": "NO_ACTIVE_BILL_FOR_ROOM", "detail": f"房间 {room.room_number} 在 {year}.{month} 无在租账单记录"},
    )


def _check_optimistic_lock(bill: Bill, expected_version: int | None, room_number: str) -> None:
    if expected_version is not None and int(bill.version) != int(expected_version):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "detail": f"{room_number} 房账单刚被其他家庭成员修改，请刷新加载最新数据",
                "current_version": bill.version,
                "room_number": room_number,
            },
        )


def _cascade_next_month(
    db: Session,
    room: Room,
    year: int,
    month: int,
    *,
    water_changed: bool,
    new_water_end_x10: int | None,
    elec_changed: bool,
    new_elec_end_x10: int | None,
) -> list[dict[str, Any]]:
    notices: list[dict[str, Any]] = []
    ny, nm = add_months(year, month, 1)
    next_bill = db.scalar(
        select(Bill).where(
            Bill.room_id == room.id,
            Bill.year == ny,
            Bill.month == nm,
            Bill.bill_type == "monthly",
        )
    )
    if next_bill is not None:
        resolved_w_start: int | None = new_water_end_x10
        resolved_e_start: int | None = new_elec_end_x10
        if (water_changed and new_water_end_x10 is None) or (elec_changed and new_elec_end_x10 is None):
            db.flush()
            next_lease = db.get(Lease, next_bill.lease_id) if next_bill.lease_id else None
            fb_w, fb_e = _resolve_start_readings_for_lease(db, room, next_lease, ny, nm)
            if new_water_end_x10 is None:
                resolved_w_start = fb_w
            if new_elec_end_x10 is None:
                resolved_e_start = fb_e

        w_need = (
            water_changed
            and (not next_bill.water_meter_reset)
            and resolved_w_start is not None
            and resolved_w_start != next_bill.water_start_x10
        )
        e_need = (
            elec_changed
            and (not next_bill.elec_meter_reset)
            and resolved_e_start is not None
            and resolved_e_start != next_bill.elec_start_x10
        )
        if w_need or e_need:
            if next_bill.is_paid:
                notices.append(
                    {
                        "type": "next_month_paid_locked",
                        "room_id": room.id,
                        "room_number": room.room_number,
                        "next_year": ny,
                        "next_month": nm,
                        "message": f"{room.room_number} 房 {ny}.{nm} 已标记收款锁定，未自动联动修改其起算读数，请按需解锁核对",
                    }
                )
            else:
                if w_need:
                    next_bill.water_start_x10 = resolved_w_start
                if e_need:
                    next_bill.elec_start_x10 = resolved_e_start
                recalculate_bill_fields(next_bill)
                next_bill.version = int(next_bill.version) + 1
                db.add(next_bill)
                notices.append(
                    {
                        "type": "next_month_synced",
                        "room_id": room.id,
                        "room_number": room.room_number,
                        "next_year": ny,
                        "next_month": nm,
                        "message": f"已自动联动更新 {room.room_number} 房 {ny}.{nm} 起算底数并重算",
                    }
                )

    # Sync rooms.last_*_reading_x10 if no strictly later month has a recorded end reading
    after_cond = or_(Bill.year > year, and_(Bill.year == year, Bill.month > month))
    if water_changed:
        db.flush()
        later_w = db.scalar(
            select(Bill.id).where(Bill.room_id == room.id, Bill.water_end_x10.is_not(None), after_cond).limit(1)
        )
        if later_w is None:
            if new_water_end_x10 is not None:
                room.last_water_reading_x10 = new_water_end_x10
                db.add(room)
            else:
                prev_w = db.scalar(
                    select(Bill.water_end_x10)
                    .where(Bill.room_id == room.id, Bill.water_end_x10.is_not(None))
                    .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
                    .limit(1)
                )
                if prev_w is not None:
                    room.last_water_reading_x10 = int(prev_w)
                else:
                    active_le = db.scalar(
                        select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True)).limit(1)
                    )
                    room.last_water_reading_x10 = int(active_le.initial_water_reading_x10) if active_le else None
                db.add(room)

    if elec_changed:
        db.flush()
        later_e = db.scalar(
            select(Bill.id).where(Bill.room_id == room.id, Bill.elec_end_x10.is_not(None), after_cond).limit(1)
        )
        if later_e is None:
            if new_elec_end_x10 is not None:
                room.last_electricity_reading_x10 = new_elec_end_x10
                db.add(room)
            else:
                prev_e = db.scalar(
                    select(Bill.elec_end_x10)
                    .where(Bill.room_id == room.id, Bill.elec_end_x10.is_not(None))
                    .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
                    .limit(1)
                )
                if prev_e is not None:
                    room.last_electricity_reading_x10 = int(prev_e)
                else:
                    active_le = db.scalar(
                        select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True)).limit(1)
                    )
                    room.last_electricity_reading_x10 = int(active_le.initial_elec_reading_x10) if active_le else None
                db.add(room)

    return notices


def _maybe_demote_empty_monthly_bill(
    db: Session,
    bill: Bill,
    room: Room,
    month_mode: str,
    changes: dict[str, Any],
) -> None:
    """Demote an unpaid monthly bill with zero charges & no end readings back to vacant_record."""
    if bill.bill_type != "monthly" or bill.is_paid:
        return
    fee_map = parse_json_dict(bill.fee_items_json)
    has_charge = (
        int(bill.rent_cents or 0) > 0
        or any(int(v) != 0 for v in fee_map.values())
        or int(bill.adjustment_cents or 0) != 0
    )
    has_readings = bill.water_end_x10 is not None or bill.elec_end_x10 is not None
    if has_charge or has_readings:
        return

    bill.bill_type = "vacant_record"
    changes["bill_type"] = {"old": "monthly", "new": "vacant_record"}

    # If an anonymous placeholder lease was auto-created for this single bill, revert room to vacant
    if bill.lease_id is not None:
        le = db.get(Lease, bill.lease_id)
        if (
            le is not None
            and le.is_active
            and not (le.tenant_name or "").strip()
            and not (le.tenant_phone or "").strip()
            and not (le.tenant_id_card or "").strip()
            and (le.tenants_json in ("", "[]"))
            and int(le.deposit_cents or 0) == 0
            and not (le.notes or "").strip()
        ):
            other_bill_count = int(
                db.scalar(
                    select(func.count(Bill.id)).where(
                        Bill.lease_id == le.id, Bill.id != bill.id
                    )
                )
                or 0
            )
            if other_bill_count == 0:
                le.is_active = False
                le.end_date = le.start_date
                le.version = int(le.version) + 1
                db.add(le)
                bill.lease_id = None
                room.status = "vacant"
                db.add(room)


def batch_update_readings(
    db: Session,
    payload: BatchReadingsRequest,
    user: User,
    ip_address: str | None = None,
) -> BatchReadingsResponse:
    building = db.get(Building, payload.building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    month_mode = _assert_writable_month(db, building.id, payload.year, payload.month)
    water_warn, elec_warn = _get_warn_thresholds(db)

    updated_rows: list[BillRowOut] = []
    all_notices: list[dict[str, Any]] = []
    changed_audit_entries: list[dict[str, Any]] = []

    for item in payload.items:
        room = db.get(Room, item.room_id)
        if room is None or room.building_id != building.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ROOM_NOT_FOUND", "detail": f"房间 ID={item.room_id} 不属于当前楼栋"},
            )

        bill = _get_or_create_target_bill(
            db, building, room, payload.year, payload.month, allow_vacant_create=True
        )
        _check_optimistic_lock(bill, item.version, room.room_number)

        if bill.is_paid and not item.force_unlock:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BILL_PAID_LOCKED",
                    "detail": f"{room.room_number} 房 {payload.year}.{payload.month} 已标记收款锁定，请先切回未收后再修改读数",
                },
            )

        changes: dict[str, Any] = {}
        action = "update_reading"
        water_changed = False
        elec_changed = False

        if item.override_water_start_x10 is not None and item.override_water_start_x10 != bill.water_start_x10:
            changes["water_start_x10"] = {"old": bill.water_start_x10, "new": item.override_water_start_x10}
            changes["water_meter_reset"] = {"old": bool(bill.water_meter_reset), "new": True if item.water_meter_reset is None else item.water_meter_reset}
            bill.water_start_x10 = item.override_water_start_x10
            bill.water_meter_reset = True if item.water_meter_reset is None else item.water_meter_reset
            action = "meter_reset"

        if item.override_elec_start_x10 is not None and item.override_elec_start_x10 != bill.elec_start_x10:
            changes["elec_start_x10"] = {"old": bill.elec_start_x10, "new": item.override_elec_start_x10}
            changes["elec_meter_reset"] = {"old": bool(bill.elec_meter_reset), "new": True if item.elec_meter_reset is None else item.elec_meter_reset}
            bill.elec_start_x10 = item.override_elec_start_x10
            bill.elec_meter_reset = True if item.elec_meter_reset is None else item.elec_meter_reset
            action = "meter_reset"

        if "water_end_x10" in item.model_fields_set and item.water_end_x10 != bill.water_end_x10:
            changes["water_end_x10"] = {"old": bill.water_end_x10, "new": item.water_end_x10}
            bill.water_end_x10 = item.water_end_x10
            water_changed = True

        if "elec_end_x10" in item.model_fields_set and item.elec_end_x10 != bill.elec_end_x10:
            changes["elec_end_x10"] = {"old": bill.elec_end_x10, "new": item.elec_end_x10}
            bill.elec_end_x10 = item.elec_end_x10
            elec_changed = True

        if item.notes is not None and item.notes != bill.notes:
            changes["notes"] = {"old": bill.notes, "new": item.notes}
            bill.notes = item.notes

        if changes:
            recalculate_bill_fields(bill)
            _maybe_demote_empty_monthly_bill(db, bill, room, month_mode, changes)
            bill.version = int(bill.version) + 1
            db.add(bill)

            notices = _cascade_next_month(
                db,
                room,
                payload.year,
                payload.month,
                water_changed=water_changed,
                new_water_end_x10=bill.water_end_x10,
                elec_changed=elec_changed,
                new_elec_end_x10=bill.elec_end_x10,
            )
            all_notices.extend(notices)

            parts = []
            if "water_start_x10" in changes:
                parts.append(f"上月水表 -> {format_reading_x10(bill.water_start_x10)}")
            if "water_end_x10" in changes:
                parts.append(f"本月水表 -> {format_reading_x10(bill.water_end_x10)}")
            if "elec_start_x10" in changes:
                parts.append(f"上月电表 -> {format_reading_x10(bill.elec_start_x10)}")
            if "elec_end_x10" in changes:
                parts.append(f"本月电表 -> {format_reading_x10(bill.elec_end_x10)}")
            unlock_tag = "（强制解锁已收单）" if (bill.is_paid and item.force_unlock) else ""
            changed_audit_entries.append(
                {
                    "bill_id": bill.id,
                    "room_id": room.id,
                    "room_number": room.room_number,
                    "action": action,
                    "parts": parts,
                    "unlock_tag": unlock_tag,
                    "changes": changes,
                }
            )

        lease = db.get(Lease, bill.lease_id) if bill.lease_id else None
        updated_rows.append(_bill_to_row_out(building, room, bill, lease, water_warn, elec_warn))

    # Single edit -> 1 detailed room log; Multi-room batch edit -> merge into 1 batch log
    if len(changed_audit_entries) == 1:
        e = changed_audit_entries[0]
        record_audit(
            db,
            user=user,
            action=e["action"],
            entity_type="bill",
            entity_id=e["bill_id"],
            building_id=building.id,
            room_number=e["room_number"],
            summary=f"录入 {building.name}-{e['room_number']} {payload.year}.{payload.month} " + "、".join(e["parts"]) + e["unlock_tag"],
            changes=e["changes"],
            ip_address=ip_address,
        )
    elif len(changed_audit_entries) > 1:
        rn_list = [e["room_number"] for e in changed_audit_entries]
        preview = "、".join(rn_list[:8]) + (f" 等 {len(rn_list)} 户" if len(rn_list) > 8 else "")
        record_audit(
            db,
            user=user,
            action="batch_update_reading",
            entity_type="bill",
            entity_id=None,
            building_id=building.id,
            room_number=None,
            summary=f"批量录入 {building.name} {payload.year}.{payload.month} 共 {len(rn_list)} 户水电读数（{preview}）",
            changes={
                "year": payload.year,
                "month": payload.month,
                "items": [
                    {
                        "bill_id": e["bill_id"],
                        "room_number": e["room_number"],
                        "changes": e["changes"],
                    }
                    for e in changed_audit_entries
                ],
            },
            ip_address=ip_address,
        )

    db.commit()
    return BatchReadingsResponse(
        updated_count=len(updated_rows),
        rows=updated_rows,
        cascade_notices=all_notices,
    )


def clear_month_readings(
    db: Session,
    payload: ClearMonthReadingsRequest,
    user: User,
    ip_address: str | None = None,
) -> ClearMonthReadingsResponse:
    building = db.get(Building, payload.building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    month_mode = _assert_writable_month(db, building.id, payload.year, payload.month)

    pairs = db.execute(
        select(Bill, Room)
        .join(Room, Bill.room_id == Room.id)
        .where(
            Bill.building_id == building.id,
            Bill.year == payload.year,
            Bill.month == payload.month,
            Bill.bill_type.in_(("monthly", "vacant_record")),
        )
        .order_by(Room.sort_order.asc(), Room.id.asc(), Bill.id.asc())
    ).all()

    skipped_paid_count = 0
    all_notices: list[dict[str, Any]] = []
    cleared_items: list[dict[str, Any]] = []

    for bill, room in pairs:
        if bill.water_end_x10 is None and bill.elec_end_x10 is None:
            continue
        if bill.is_paid:
            skipped_paid_count += 1
            continue

        changes: dict[str, Any] = {}
        water_changed = False
        elec_changed = False

        if bill.water_end_x10 is not None:
            changes["water_end_x10"] = {"old": bill.water_end_x10, "new": None}
            bill.water_end_x10 = None
            water_changed = True

        if bill.elec_end_x10 is not None:
            changes["elec_end_x10"] = {"old": bill.elec_end_x10, "new": None}
            bill.elec_end_x10 = None
            elec_changed = True

        recalculate_bill_fields(bill)
        _maybe_demote_empty_monthly_bill(db, bill, room, month_mode, changes)
        bill.version = int(bill.version) + 1
        db.add(bill)
        db.flush()

        notices = _cascade_next_month(
            db,
            room,
            payload.year,
            payload.month,
            water_changed=water_changed,
            new_water_end_x10=None,
            elec_changed=elec_changed,
            new_elec_end_x10=None,
        )
        all_notices.extend(notices)

        cleared_items.append(
            {
                "bill_id": bill.id,
                "room_number": room.room_number,
                "changes": changes,
            }
        )

    if cleared_items:
        rn_list = [x["room_number"] for x in cleared_items]
        preview = "、".join(rn_list[:8]) + (f" 等 {len(rn_list)} 户" if len(rn_list) > 8 else "")
        skip_suffix = f"（跳过已收锁定 {skipped_paid_count} 户）" if skipped_paid_count > 0 else ""
        record_audit(
            db,
            user=user,
            action="clear_month_readings",
            entity_type="bill",
            entity_id=cleared_items[0]["bill_id"] if len(cleared_items) == 1 else None,
            building_id=building.id,
            room_number=rn_list[0] if len(rn_list) == 1 else None,
            summary=f"一键清除 {building.name} {payload.year}.{payload.month} 共 {len(rn_list)} 户当月水电读数（{preview}）{skip_suffix}",
            changes={
                "year": payload.year,
                "month": payload.month,
                "items": cleared_items,
            },
            ip_address=ip_address,
        )
        db.commit()

    return ClearMonthReadingsResponse(
        cleared_count=len(cleared_items),
        skipped_paid_count=skipped_paid_count,
        cascade_notices=all_notices,
    )


def adjust_bill_row(
    db: Session,
    payload: BillAdjustRequest,
    user: User,
    ip_address: str | None = None,
) -> BillRowOut:
    room = db.get(Room, payload.room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    building = db.get(Building, room.building_id)
    assert building is not None

    month_mode = _assert_writable_month(db, building.id, payload.year, payload.month)

    bill = _get_or_create_target_bill(
        db,
        building,
        room,
        payload.year,
        payload.month,
        bill_id=payload.bill_id,
        allow_vacant_create=True,
    )
    _check_optimistic_lock(bill, payload.version, room.room_number)

    if bill.is_paid and not payload.force_unlock:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BILL_PAID_LOCKED",
                "detail": f"{room.room_number} 房 {payload.year}.{payload.month} 已标记收款锁定，请先切回未收后再修改金额",
            },
        )

    changes: dict[str, Any] = {}
    if payload.rent_cents is not None and payload.rent_cents != bill.rent_cents:
        changes["rent_cents"] = {"old": bill.rent_cents, "new": payload.rent_cents}
        bill.rent_cents = payload.rent_cents

    if payload.fee_items is not None:
        old_fees = parse_json_dict(bill.fee_items_json)
        new_fees = {
            str(k): int(v)
            for k, v in payload.fee_items.items()
            if str(k).strip() and int(v) != 0
        }
        if new_fees != old_fees:
            changes["fee_items"] = {"old": old_fees, "new": new_fees}
            bill.fee_items_json = serialize_fee_items(new_fees)

    if payload.adjustment_cents is not None and payload.adjustment_cents != bill.adjustment_cents:
        changes["adjustment_cents"] = {"old": bill.adjustment_cents, "new": payload.adjustment_cents}
        bill.adjustment_cents = payload.adjustment_cents

    if payload.notes is not None and payload.notes != bill.notes:
        changes["notes"] = {"old": bill.notes, "new": payload.notes}
        bill.notes = payload.notes

    # Promote vacant_record -> monthly when a charge is entered;
    # symmetrically demote unpaid monthly -> vacant_record when all charges & readings are cleared/zero.
    fee_map_now = parse_json_dict(bill.fee_items_json)
    has_charge = bill.rent_cents > 0 or any(v != 0 for v in fee_map_now.values()) or bill.adjustment_cents != 0
    if bill.bill_type == "vacant_record" and has_charge:
        bill.bill_type = "monthly"
        changes["bill_type"] = {"old": "vacant_record", "new": "monthly"}
        # If editing an active month for a currently vacant room with positive rent, auto-create minimal active lease
        if month_mode == "active" and bill.rent_cents > 0:
            existing_le = db.scalar(
                select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True))
            )
            if existing_le is None:
                py, pm = add_months(payload.year, payload.month, -1)
                new_le = Lease(
                    room_id=room.id,
                    rent_cents=bill.rent_cents,
                    fixed_fees_json=bill.fee_items_json,
                    initial_water_reading_x10=bill.water_start_x10 or room.last_water_reading_x10 or 0,
                    initial_elec_reading_x10=bill.elec_start_x10 or room.last_electricity_reading_x10 or 0,
                    start_date=date(py, pm, 1),
                    is_active=True,
                    version=1,
                )
                db.add(new_le)
                db.flush()
                bill.lease_id = new_le.id
                room.status = "occupied"
                db.add(room)
    else:
        _maybe_demote_empty_monthly_bill(db, bill, room, month_mode, changes)

    if changes:
        recalculate_bill_fields(bill)
        bill.version = int(bill.version) + 1
        db.add(bill)
        record_audit(
            db,
            user=user,
            action="update_bill",
            entity_type="bill",
            entity_id=bill.id,
            building_id=building.id,
            room_number=room.room_number,
            summary=f"修改 {building.name}-{room.room_number} {payload.year}.{payload.month} 账单（总计 {bill.total_cents/100:.2f} 元）",
            changes=changes,
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(bill)

    water_warn, elec_warn = _get_warn_thresholds(db)
    lease = db.get(Lease, bill.lease_id) if bill.lease_id else None
    return _bill_to_row_out(building, room, bill, lease, water_warn, elec_warn)


def toggle_pay_status(
    db: Session,
    payload: PayStatusRequest,
    user: User,
    ip_address: str | None = None,
) -> BillRowOut:
    room = db.get(Room, payload.room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    building = db.get(Building, room.building_id)
    assert building is not None

    bill = _get_or_create_target_bill(
        db, building, room, payload.year, payload.month, bill_id=payload.bill_id
    )
    _check_optimistic_lock(bill, payload.version, room.room_number)

    old_paid = bool(bill.is_paid)
    if old_paid != payload.is_paid or (payload.notes is not None and payload.notes != bill.notes):
        bill.is_paid = payload.is_paid
        bill.paid_at = utcnow() if payload.is_paid else None
        bill.paid_by_user_id = user.id if payload.is_paid else None
        if payload.notes is not None:
            bill.notes = payload.notes
        bill.version = int(bill.version) + 1
        db.add(bill)
        record_audit(
            db,
            user=user,
            action="toggle_paid",
            entity_type="bill",
            entity_id=bill.id,
            building_id=building.id,
            room_number=room.room_number,
            summary=f"将 {building.name}-{room.room_number} {payload.year}.{payload.month} 标记为「{'已收' if payload.is_paid else '未收'}」",
            changes={"is_paid": {"old": old_paid, "new": payload.is_paid}},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(bill)

    water_warn, elec_warn = _get_warn_thresholds(db)
    lease = db.get(Lease, bill.lease_id) if bill.lease_id else None
    return _bill_to_row_out(building, room, bill, lease, water_warn, elec_warn)


def batch_toggle_pay_status(
    db: Session,
    payload: BatchPayStatusRequest,
    user: User,
    ip_address: str | None = None,
) -> list[BillRowOut]:
    results: list[BillRowOut] = []
    water_warn, elec_warn = _get_warn_thresholds(db)
    changed_items: list[dict[str, Any]] = []
    building_names: list[str] = []
    first_building_id: int | None = None

    for item in payload.items:
        room = db.get(Room, item.room_id)
        if room is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ROOM_NOT_FOUND", "detail": f"房间 ID={item.room_id} 不存在"},
            )
        building = db.get(Building, room.building_id)
        assert building is not None
        if first_building_id is None:
            first_building_id = building.id
        if building.name not in building_names:
            building_names.append(building.name)

        bill = _get_or_create_target_bill(
            db, building, room, payload.year, payload.month, bill_id=item.bill_id
        )
        _check_optimistic_lock(bill, item.version, room.room_number)

        if bool(bill.is_paid) != payload.is_paid:
            old_paid = bool(bill.is_paid)
            bill.is_paid = payload.is_paid
            bill.paid_at = utcnow() if payload.is_paid else None
            bill.paid_by_user_id = user.id if payload.is_paid else None
            bill.version = int(bill.version) + 1
            db.add(bill)
            changed_items.append(
                {
                    "bill_id": bill.id,
                    "room_number": room.room_number,
                    "old_is_paid": old_paid,
                    "new_is_paid": payload.is_paid,
                }
            )

        lease = db.get(Lease, bill.lease_id) if bill.lease_id else None
        results.append(_bill_to_row_out(building, room, bill, lease, water_warn, elec_warn))

    # Merge entire batch pay-status change into ONE concise audit log entry
    if changed_items:
        label = "已收" if payload.is_paid else "未收"
        b_label = "、".join(building_names)
        rn_list = [x["room_number"] for x in changed_items]
        rn_preview = "、".join(rn_list[:10]) + (f" 等共 {len(rn_list)} 户" if len(rn_list) > 10 else "")
        record_audit(
            db,
            user=user,
            action="batch_toggle_paid",
            entity_type="bill",
            entity_id=changed_items[0]["bill_id"] if len(changed_items) == 1 else None,
            building_id=first_building_id,
            room_number=rn_list[0] if len(rn_list) == 1 else None,
            summary=f"批量将 {b_label} {payload.year}.{payload.month} 共 {len(rn_list)} 户（{rn_preview}）标记为「{label}」",
            changes={
                "year": payload.year,
                "month": payload.month,
                "is_paid": payload.is_paid,
                "items": changed_items,
            },
            ip_address=ip_address,
        )

    db.commit()
    return results


def compute_dashboard_summary(
    db: Session,
    *,
    year: int,
    month: int,
    building_id: int | None = None,
) -> DashboardSummaryOut:
    if building_id is not None:
        building = db.get(Building, building_id)
        if building is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
            )
        buildings = [building]
    else:
        buildings = db.scalars(
            select(Building).where(Building.is_archived.is_(False)).order_by(Building.id.asc())
        ).all()

    total_receivable = 0
    total_paid = 0
    total_unpaid = 0
    paid_count = 0
    unpaid_count = 0
    total_rooms = 0
    occupied_rooms = 0
    modes: set[str] = set()

    for b in buildings:
        rooms = db.scalars(
            select(Room).where(Room.building_id == b.id, Room.is_archived.is_(False))
        ).all()
        total_rooms += len(rooms)
        occupied_rooms += sum(1 for r in rooms if r.status == "occupied")

        sheet = get_monthly_sheet(db, b.id, year, month, include_vacant=False)
        modes.add(sheet.month_mode)

        # Future readonly months are strictly excluded from receivables/unpaid stats
        if sheet.month_mode == "future_readonly":
            continue

        for row in [*sheet.rows, *sheet.checkout_rows]:
            if row.bill_type not in ("monthly", "checkout"):
                continue
            total_receivable += row.total_cents
            if row.is_paid:
                total_paid += row.total_cents
                paid_count += 1
            else:
                total_unpaid += row.total_cents
                if row.total_cents > 0:
                    unpaid_count += 1

    vacant_rooms = max(0, total_rooms - occupied_rooms)
    occ_rate = round((occupied_rooms / total_rooms) * 100.0, 1) if total_rooms > 0 else 0.0

    if not modes:
        today = get_today()
        mode = "future_readonly" if (year, month) > add_months(today.year, today.month, 1) else "active"
    elif "active" in modes:
        mode = "active"
    elif "persisted_history" in modes:
        mode = "persisted_history"
    else:
        mode = "future_readonly"

    return DashboardSummaryOut(
        year=year,
        month=month,
        building_id=building_id,
        month_mode=mode,
        total_receivable_cents=total_receivable,
        total_paid_cents=total_paid,
        total_unpaid_cents=total_unpaid,
        paid_count=paid_count,
        unpaid_count=unpaid_count,
        total_rooms=total_rooms,
        occupied_rooms=occupied_rooms,
        vacant_rooms=vacant_rooms,
        occupancy_rate=occ_rate,
    )
