from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.property import lease_to_summary
from app.core.database import get_db
from app.core.security import get_client_ip, get_current_user
from app.models.auth import User, utcnow
from app.models.property import Bill, Building, Lease, Room
from app.schemas.property import (
    BillBriefOut,
    CheckInRequest,
    CheckOutRequest,
    LeaseSummaryOut,
    LeaseUpdateRequest,
)
from app.services.audit_service import record_audit
from app.services.billing_engine import (
    apply_tenants_to_lease,
    effective_elec_rate_cents,
    effective_water_rate_cents,
    normalize_tenants_input,
    parse_json_dict,
    parse_lease_tenants,
    recalculate_bill_fields,
    redact_tenants_for_audit,
    serialize_fee_items,
)

router = APIRouter(prefix="/leases", tags=["leases"])


@router.post("/check-in", response_model=LeaseSummaryOut, status_code=status.HTTP_201_CREATED)
def check_in(
    payload: CheckInRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeaseSummaryOut:
    room = db.get(Room, payload.room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    if room.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ROOM_ARCHIVED", "detail": "已归档房间不能办理入住，请先由管理员恢复"},
        )

    existing_active = db.scalar(
        select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True))
    )
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ROOM_ALREADY_OCCUPIED", "detail": "该房间已有生效中的租约，请先办理退租"},
        )

    building = db.get(Building, room.building_id)
    assert building is not None

    if payload.tenants is not None:
        normalized_tenants = normalize_tenants_input(
            [t.model_dump() for t in payload.tenants], existing=[]
        )
    else:
        normalized_tenants = normalize_tenants_input(
            [
                {
                    "uid": "t1",
                    "name": payload.tenant_name,
                    "phone": payload.tenant_phone,
                    "id_card": payload.tenant_id_card,
                }
            ],
            existing=[],
        )

    lease = Lease(
        room_id=room.id,
        rent_cents=payload.rent_cents,
        deposit_cents=payload.deposit_cents,
        fixed_fees_json=serialize_fee_items(payload.fixed_fees),
        initial_water_reading_x10=payload.initial_water_reading_x10,
        initial_elec_reading_x10=payload.initial_elec_reading_x10,
        start_date=payload.start_date,
        is_active=True,
        version=1,
        notes=payload.notes,
    )
    apply_tenants_to_lease(lease, normalized_tenants)
    db.add(lease)

    room.status = "occupied"
    room.last_water_reading_x10 = payload.initial_water_reading_x10
    room.last_electricity_reading_x10 = payload.initial_elec_reading_x10
    db.add(room)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CONCURRENT_CHECK_IN", "detail": "该房间刚刚已被其他成员办理入住，请刷新重试"},
        ) from exc

    tenant_label = lease.tenant_name or "未填姓名"
    record_audit(
        db,
        user=current_user,
        action="check_in",
        entity_type="lease",
        entity_id=lease.id,
        building_id=building.id,
        room_number=room.room_number,
        summary=(
            f"为「{building.name}-{room.room_number}」办理入住（租户：{tenant_label}，"
            f"月租 {lease.rent_cents/100:.2f} 元，起租 {lease.start_date.isoformat()}）"
        ),
        changes={
            "rent_cents": lease.rent_cents,
            "deposit_cents": lease.deposit_cents,
            "fixed_fees": parse_json_dict(lease.fixed_fees_json),
            "initial_water_reading_x10": lease.initial_water_reading_x10,
            "initial_elec_reading_x10": lease.initial_elec_reading_x10,
            "start_date": lease.start_date.isoformat(),
        },
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(lease)
    out = lease_to_summary(lease)
    assert out is not None
    return out


@router.get("/{lease_id}/id-card")
def reveal_lease_id_card(
    lease_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    lease = db.get(Lease, lease_id)
    if lease is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "LEASE_NOT_FOUND", "detail": "租约不存在"},
        )
    room = db.get(Room, lease.room_id)
    assert room is not None

    record_audit(
        db,
        user=current_user,
        action="reveal_id_card",
        entity_type="lease",
        entity_id=lease.id,
        building_id=room.building_id,
        room_number=room.room_number,
        summary=f"{current_user.display_name} 查看了 {room.room_number} 房租户身份证原值",
        ip_address=get_client_ip(request),
    )
    db.commit()
    tenants = parse_lease_tenants(lease)
    return {
        "lease_id": lease.id,
        "tenant_id_card": lease.tenant_id_card or "",
        "tenants": [
            {"uid": t["uid"], "name": t["name"], "id_card": t["id_card"]}
            for t in tenants
        ],
    }


@router.put("/{lease_id}", response_model=LeaseSummaryOut)
def update_lease(
    lease_id: int,
    payload: LeaseUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeaseSummaryOut:
    lease = db.get(Lease, lease_id)
    if lease is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "LEASE_NOT_FOUND", "detail": "租约不存在"},
        )
    if int(lease.version) != int(payload.version):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "detail": "该租约已被其他家庭成员更新，请刷新加载最新数据后再保存",
                "current_version": lease.version,
            },
        )

    room = db.get(Room, lease.room_id)
    assert room is not None
    building = db.get(Building, room.building_id)
    assert building is not None

    changes: dict = {}
    if payload.tenants is not None:
        old_tenants = parse_lease_tenants(lease)
        new_tenants = normalize_tenants_input(
            [t.model_dump() for t in payload.tenants], existing=old_tenants
        )
        if new_tenants != old_tenants:
            changes["tenants"] = {
                "old": redact_tenants_for_audit(old_tenants),
                "new": redact_tenants_for_audit(new_tenants),
            }
            apply_tenants_to_lease(lease, new_tenants)
    else:
        legacy_touched = False
        old_tenants = parse_lease_tenants(lease)
        if payload.tenant_name is not None:
            val = payload.tenant_name.strip() or None
            if val != lease.tenant_name:
                changes["tenant_name"] = {"old": lease.tenant_name, "new": val}
                lease.tenant_name = val
                legacy_touched = True

        if payload.tenant_phone is not None:
            val = payload.tenant_phone.strip() or None
            if val != lease.tenant_phone:
                changes["tenant_phone"] = {"old": lease.tenant_phone, "new": val}
                lease.tenant_phone = val
                legacy_touched = True

        if payload.tenant_id_card is not None:
            val = payload.tenant_id_card.strip() or None
            if val != lease.tenant_id_card:
                changes["tenant_id_card"] = {"updated": True}
                lease.tenant_id_card = val
                legacy_touched = True

        if legacy_touched:
            if old_tenants:
                updated_first = {
                    "uid": old_tenants[0]["uid"],
                    "name": (lease.tenant_name or "").strip(),
                    "phone": (lease.tenant_phone or "").strip(),
                    "id_card": (lease.tenant_id_card or "").strip(),
                }
                merged = [updated_first] + old_tenants[1:]
                merged = [t for t in merged if t["name"] or t["phone"] or t["id_card"]]
            else:
                merged = normalize_tenants_input(
                    [
                        {
                            "uid": "t1",
                            "name": lease.tenant_name,
                            "phone": lease.tenant_phone,
                            "id_card": lease.tenant_id_card,
                        }
                    ],
                    existing=[],
                )
            apply_tenants_to_lease(lease, merged)

    if payload.rent_cents is not None and payload.rent_cents != lease.rent_cents:
        changes["rent_cents"] = {"old": lease.rent_cents, "new": payload.rent_cents}
        lease.rent_cents = payload.rent_cents

    if payload.deposit_cents is not None and payload.deposit_cents != lease.deposit_cents:
        changes["deposit_cents"] = {"old": lease.deposit_cents, "new": payload.deposit_cents}
        lease.deposit_cents = payload.deposit_cents

    if payload.fixed_fees is not None:
        old_fees = parse_json_dict(lease.fixed_fees_json)
        new_fees = {str(k): int(v) for k, v in payload.fixed_fees.items() if str(k).strip()}
        if new_fees != old_fees:
            changes["fixed_fees"] = {"old": old_fees, "new": new_fees}
            lease.fixed_fees_json = serialize_fee_items(new_fees)

    if (
        payload.initial_water_reading_x10 is not None
        and payload.initial_water_reading_x10 != lease.initial_water_reading_x10
    ):
        changes["initial_water_reading_x10"] = {
            "old": lease.initial_water_reading_x10,
            "new": payload.initial_water_reading_x10,
        }
        lease.initial_water_reading_x10 = payload.initial_water_reading_x10

    if (
        payload.initial_elec_reading_x10 is not None
        and payload.initial_elec_reading_x10 != lease.initial_elec_reading_x10
    ):
        changes["initial_elec_reading_x10"] = {
            "old": lease.initial_elec_reading_x10,
            "new": payload.initial_elec_reading_x10,
        }
        lease.initial_elec_reading_x10 = payload.initial_elec_reading_x10

    if payload.start_date is not None and payload.start_date != lease.start_date:
        changes["start_date"] = {
            "old": lease.start_date.isoformat(),
            "new": payload.start_date.isoformat(),
        }
        lease.start_date = payload.start_date

    if payload.notes is not None and payload.notes != lease.notes:
        changes["notes"] = {"old": lease.notes, "new": payload.notes}
        lease.notes = payload.notes

    synced_bills = 0
    if payload.sync_unpaid_bills and ("rent_cents" in changes or "fixed_fees" in changes):
        unpaid_bills = db.scalars(
            select(Bill).where(
                Bill.lease_id == lease.id,
                Bill.bill_type == "monthly",
                Bill.is_paid.is_(False),
            )
        ).all()
        for b in unpaid_bills:
            b.rent_cents = lease.rent_cents
            b.fee_items_json = lease.fixed_fees_json
            recalculate_bill_fields(b)
            b.version = int(b.version) + 1
            db.add(b)
            synced_bills += 1

    if changes:
        lease.version = int(lease.version) + 1
        db.add(lease)
        record_audit(
            db,
            user=current_user,
            action="update_lease",
            entity_type="lease",
            entity_id=lease.id,
            building_id=building.id,
            room_number=room.room_number,
            summary=f"编辑「{building.name}-{room.room_number}」在租信息"
            + (f"（同步更新 {synced_bills} 份未收账单）" if synced_bills else ""),
            changes=changes,
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(lease)

    out = lease_to_summary(lease)
    assert out is not None
    return out


@router.post("/{lease_id}/check-out", response_model=BillBriefOut)
def check_out(
    lease_id: int,
    payload: CheckOutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BillBriefOut:
    lease = db.get(Lease, lease_id)
    if lease is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "LEASE_NOT_FOUND", "detail": "租约不存在"},
        )
    if not lease.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "LEASE_ALREADY_CLOSED", "detail": "该租约已经办理过退租"},
        )

    room = db.get(Room, lease.room_id)
    assert room is not None
    building = db.get(Building, room.building_id)
    assert building is not None

    # Determine starting meter readings from latest prior bill of this lease, fallback to lease initial readings
    latest_water_bill = db.scalar(
        select(Bill)
        .where(Bill.lease_id == lease.id, Bill.water_end_x10.is_not(None))
        .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
    )
    latest_elec_bill = db.scalar(
        select(Bill)
        .where(Bill.lease_id == lease.id, Bill.elec_end_x10.is_not(None))
        .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
    )

    water_start = (
        payload.water_start_x10
        if payload.water_start_x10 is not None
        else (
            int(latest_water_bill.water_end_x10)
            if latest_water_bill is not None and latest_water_bill.water_end_x10 is not None
            else int(lease.initial_water_reading_x10)
        )
    )
    elec_start = (
        payload.elec_start_x10
        if payload.elec_start_x10 is not None
        else (
            int(latest_elec_bill.elec_end_x10)
            if latest_elec_bill is not None and latest_elec_bill.elec_end_x10 is not None
            else int(lease.initial_elec_reading_x10)
        )
    )

    bill = Bill(
        building_id=building.id,
        room_id=room.id,
        lease_id=lease.id,
        year=payload.end_date.year,
        month=payload.end_date.month,
        bill_type="checkout",
        water_start_x10=water_start,
        water_end_x10=payload.final_water_reading_x10,
        water_rate_cents=effective_water_rate_cents(building, room),
        elec_start_x10=elec_start,
        elec_end_x10=payload.final_elec_reading_x10,
        elec_rate_cents=effective_elec_rate_cents(building, room),
        rent_cents=payload.rent_cents,
        fee_items_json=serialize_fee_items(payload.fee_items),
        adjustment_cents=payload.adjustment_cents,
        is_paid=payload.is_paid,
        paid_at=utcnow() if payload.is_paid else None,
        paid_by_user_id=current_user.id if payload.is_paid else None,
        version=1,
        notes=payload.notes or f"退租结算 ({payload.end_date.isoformat()})",
    )
    recalculate_bill_fields(bill)
    db.add(bill)

    lease.is_active = False
    lease.end_date = payload.end_date
    lease.version = int(lease.version) + 1
    db.add(lease)

    room.status = "vacant"
    room.last_water_reading_x10 = payload.final_water_reading_x10
    room.last_electricity_reading_x10 = payload.final_elec_reading_x10
    db.add(room)

    db.flush()

    record_audit(
        db,
        user=current_user,
        action="check_out",
        entity_type="bill",
        entity_id=bill.id,
        building_id=building.id,
        room_number=room.room_number,
        summary=(
            f"为「{building.name}-{room.room_number}」办理退租结算（结算租金 {bill.rent_cents/100:.2f} 元，"
            f"水电 {(bill.water_fee_cents + bill.elec_fee_cents)/100:.2f} 元，"
            f"押金/调整 {bill.adjustment_cents/100:.2f} 元，实结 {bill.total_cents/100:.2f} 元）"
        ),
        changes={
            "end_date": payload.end_date.isoformat(),
            "water_start_x10": water_start,
            "water_end_x10": payload.final_water_reading_x10,
            "elec_start_x10": elec_start,
            "elec_end_x10": payload.final_elec_reading_x10,
            "rent_cents": bill.rent_cents,
            "adjustment_cents": bill.adjustment_cents,
            "total_cents": bill.total_cents,
        },
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(bill)

    return BillBriefOut(
        id=bill.id,
        year=bill.year,
        month=bill.month,
        bill_type=bill.bill_type,
        water_start_x10=bill.water_start_x10,
        water_end_x10=bill.water_end_x10,
        water_usage_x10=bill.water_usage_x10,
        water_fee_cents=bill.water_fee_cents,
        elec_start_x10=bill.elec_start_x10,
        elec_end_x10=bill.elec_end_x10,
        elec_usage_x10=bill.elec_usage_x10,
        elec_fee_cents=bill.elec_fee_cents,
        rent_cents=bill.rent_cents,
        other_fees_total_cents=bill.other_fees_total_cents,
        adjustment_cents=bill.adjustment_cents,
        total_cents=bill.total_cents,
        is_paid=bill.is_paid,
        notes=bill.notes,
    )
