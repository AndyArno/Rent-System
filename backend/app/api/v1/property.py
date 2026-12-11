from __future__ import annotations

import json
import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_client_ip, get_current_user, require_admin
from app.models.auth import AuditLog, User, utcnow
from app.models.property import Bill, Building, Lease, Room
from app.schemas.property import (
    ArchiveToggleRequest,
    BillBriefOut,
    BuildingCreateRequest,
    BuildingOut,
    BuildingReorderRequest,
    BuildingUpdateRequest,
    LeaseSummaryOut,
    RoomBatchCreateOut,
    RoomBatchCreateRequest,
    RoomCreateRequest,
    RoomHistoryOut,
    RoomOut,
    RoomUpdateRequest,
    TenantOut,
)
from app.services.audit_service import record_audit
from app.services.billing_engine import (
    effective_elec_rate_cents,
    effective_water_rate_cents,
    infer_floor_from_room_number,
    mask_id_card,
    parse_json_dict,
    parse_json_list,
    parse_lease_tenants,
    recalculate_bill_fields,
    sort_key_room_number,
)

router = APIRouter(tags=["property"])


def lease_to_summary(lease: Lease | None) -> LeaseSummaryOut | None:
    if lease is None:
        return None
    raw_tenants = parse_lease_tenants(lease)
    tenants_out = [
        TenantOut(
            uid=t["uid"],
            name=t["name"],
            phone=t["phone"],
            id_card_masked=mask_id_card(t["id_card"]) if t["id_card"] else None,
            has_id_card=bool(t["id_card"]),
        )
        for t in raw_tenants
    ]
    any_id_card = any(t.has_id_card for t in tenants_out) or bool(
        lease.tenant_id_card and lease.tenant_id_card.strip()
    )
    return LeaseSummaryOut(
        id=lease.id,
        room_id=lease.room_id,
        tenant_name=lease.tenant_name,
        tenant_phone=lease.tenant_phone,
        tenant_id_card_masked=mask_id_card(lease.tenant_id_card),
        has_id_card=any_id_card,
        tenants=tenants_out,
        rent_cents=lease.rent_cents,
        deposit_cents=lease.deposit_cents,
        fixed_fees=parse_json_dict(lease.fixed_fees_json),
        initial_water_reading_x10=lease.initial_water_reading_x10,
        initial_elec_reading_x10=lease.initial_elec_reading_x10,
        start_date=lease.start_date,
        end_date=lease.end_date,
        is_active=lease.is_active,
        version=lease.version,
        notes=lease.notes,
    )


def room_to_out(building: Building, room: Room, active_lease: Lease | None = None) -> RoomOut:
    return RoomOut(
        id=room.id,
        building_id=room.building_id,
        room_number=room.room_number,
        floor=room.floor,
        sort_order=room.sort_order,
        status=room.status,
        water_rate_cents=room.water_rate_cents,
        electricity_rate_cents=room.electricity_rate_cents,
        effective_water_rate_cents=effective_water_rate_cents(building, room),
        effective_electricity_rate_cents=effective_elec_rate_cents(building, room),
        last_water_reading_x10=room.last_water_reading_x10,
        last_electricity_reading_x10=room.last_electricity_reading_x10,
        is_archived=room.is_archived,
        archived_at=room.archived_at,
        notes=room.notes,
        active_lease=lease_to_summary(active_lease),
    )


def building_to_out(
    db: Session, building: Building, synced_unpaid_bills_count: int = 0
) -> BuildingOut:
    total_rooms = int(
        db.scalar(
            select(func.count(Room.id)).where(
                Room.building_id == building.id,
                Room.is_archived.is_(False),
                Room.is_deleted.is_(False),
            )
        )
        or 0
    )
    occupied_rooms = int(
        db.scalar(
            select(func.count(Room.id)).where(
                Room.building_id == building.id,
                Room.is_archived.is_(False),
                Room.is_deleted.is_(False),
                Room.status == "occupied",
            )
        )
        or 0
    )
    return BuildingOut(
        id=building.id,
        name=building.name,
        default_water_rate_cents=building.default_water_rate_cents,
        default_electricity_rate_cents=building.default_electricity_rate_cents,
        enabled_fee_names=parse_json_list(building.enabled_fee_names_json),
        display_round_to_yuan=building.display_round_to_yuan,
        sort_order=building.sort_order,
        is_archived=building.is_archived,
        archived_at=building.archived_at,
        notes=building.notes,
        room_count=total_rooms,
        occupied_count=occupied_rooms,
        synced_unpaid_bills_count=synced_unpaid_bills_count,
    )


@router.get("/buildings", response_model=list[BuildingOut])
def list_buildings(
    include_archived: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BuildingOut]:
    effective_include_archived = include_archived and (current_user.role == "admin")
    stmt = (
        select(Building)
        .where(Building.is_deleted.is_(False))
        .order_by(Building.sort_order.asc(), Building.id.asc())
    )
    if not effective_include_archived:
        stmt = stmt.where(Building.is_archived.is_(False))
    rows = db.scalars(stmt).all()
    return [building_to_out(db, b) for b in rows]


@router.post("/buildings/reorder", response_model=list[BuildingOut])
def reorder_buildings(
    payload: BuildingReorderRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BuildingOut]:
    ordered_ids: list[int] = []
    seen: set[int] = set()
    for bid in payload.building_ids:
        if bid not in seen:
            seen.add(bid)
            ordered_ids.append(bid)

    existing = {
        b.id: b
        for b in db.scalars(
            select(Building)
            .where(Building.is_deleted.is_(False))
            .order_by(Building.sort_order.asc(), Building.id.asc())
        ).all()
    }

    rank = 1
    ordered_names: list[str] = []
    for bid in ordered_ids:
        b = existing.pop(bid, None)
        if b is not None:
            b.sort_order = rank
            db.add(b)
            ordered_names.append(b.name)
            rank += 1
    for b in existing.values():
        b.sort_order = rank
        db.add(b)
        rank += 1

    if ordered_names:
        record_audit(
            db,
            user=current_user,
            action="reorder_buildings",
            entity_type="building",
            summary=f"调整楼栋显示顺序：{' → '.join(ordered_names)}",
            changes={"building_ids": ordered_ids},
            ip_address=get_client_ip(request),
        )
    db.commit()

    rows = db.scalars(
        select(Building)
        .where(Building.is_deleted.is_(False))
        .order_by(Building.sort_order.asc(), Building.id.asc())
    ).all()
    return [building_to_out(db, b) for b in rows]


@router.post("/buildings", response_model=BuildingOut, status_code=status.HTTP_201_CREATED)
def create_building(
    payload: BuildingCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BuildingOut:
    name = " ".join(payload.name.strip().split())
    existing = db.scalar(select(Building).where(Building.name == name))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "BUILDING_EXISTS", "detail": f"楼栋「{name}」已存在"},
        )

    cleaned_fees = [f.strip() for f in payload.enabled_fee_names if f.strip()]
    max_order = int(db.scalar(select(func.coalesce(func.max(Building.sort_order), 0))) or 0)
    building = Building(
        name=name,
        default_water_rate_cents=payload.default_water_rate_cents,
        default_electricity_rate_cents=payload.default_electricity_rate_cents,
        enabled_fee_names_json=json.dumps(cleaned_fees, ensure_ascii=False),
        display_round_to_yuan=payload.display_round_to_yuan,
        sort_order=max_order + 1,
        notes=payload.notes,
    )
    db.add(building)
    db.flush()

    record_audit(
        db,
        user=current_user,
        action="create_building",
        entity_type="building",
        entity_id=building.id,
        building_id=building.id,
        summary=f"新建楼栋「{name}」（默认水价 {building.default_water_rate_cents/100:.2f}、电价 {building.default_electricity_rate_cents/100:.2f}）",
        changes={
            "name": name,
            "default_water_rate_cents": building.default_water_rate_cents,
            "default_electricity_rate_cents": building.default_electricity_rate_cents,
            "enabled_fee_names": cleaned_fees,
        },
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(building)
    return building_to_out(db, building)


@router.put("/buildings/{building_id}", response_model=BuildingOut)
def update_building(
    building_id: int,
    payload: BuildingUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BuildingOut:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    changes: dict = {}
    water_rate_changed = False
    elec_rate_changed = False

    if payload.name is not None:
        new_name = " ".join(payload.name.strip().split())
        if new_name != building.name:
            dup = db.scalar(
                select(Building).where(Building.name == new_name, Building.id != building.id)
            )
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "BUILDING_EXISTS", "detail": f"楼栋「{new_name}」已存在"},
                )
            changes["name"] = {"old": building.name, "new": new_name}
            building.name = new_name

    if (
        payload.default_water_rate_cents is not None
        and payload.default_water_rate_cents != building.default_water_rate_cents
    ):
        changes["default_water_rate_cents"] = {
            "old": building.default_water_rate_cents,
            "new": payload.default_water_rate_cents,
        }
        building.default_water_rate_cents = payload.default_water_rate_cents
        water_rate_changed = True

    if (
        payload.default_electricity_rate_cents is not None
        and payload.default_electricity_rate_cents != building.default_electricity_rate_cents
    ):
        changes["default_electricity_rate_cents"] = {
            "old": building.default_electricity_rate_cents,
            "new": payload.default_electricity_rate_cents,
        }
        building.default_electricity_rate_cents = payload.default_electricity_rate_cents
        elec_rate_changed = True

    if payload.enabled_fee_names is not None:
        cleaned_fees = [f.strip() for f in payload.enabled_fee_names if f.strip()]
        old_fees = parse_json_list(building.enabled_fee_names_json)
        if cleaned_fees != old_fees:
            changes["enabled_fee_names"] = {"old": old_fees, "new": cleaned_fees}
            building.enabled_fee_names_json = json.dumps(cleaned_fees, ensure_ascii=False)

    if (
        payload.display_round_to_yuan is not None
        and payload.display_round_to_yuan != building.display_round_to_yuan
    ):
        changes["display_round_to_yuan"] = {
            "old": building.display_round_to_yuan,
            "new": payload.display_round_to_yuan,
        }
        building.display_round_to_yuan = payload.display_round_to_yuan

    if payload.notes is not None and payload.notes != building.notes:
        changes["notes"] = {"old": building.notes, "new": payload.notes}
        building.notes = payload.notes

    synced_count = 0
    if payload.sync_current_month_unpaid and (water_rate_changed or elec_rate_changed):
        today = date.today()
        target_year = payload.sync_year or today.year
        target_month = payload.sync_month or today.month

        unpaid_bills = db.scalars(
            select(Bill).where(
                Bill.building_id == building.id,
                Bill.year == target_year,
                Bill.month == target_month,
                Bill.bill_type == "monthly",
                Bill.is_paid.is_(False),
            )
        ).all()

        room_map = {
            r.id: r
            for r in db.scalars(select(Room).where(Room.building_id == building.id)).all()
        }
        for bill in unpaid_bills:
            room = room_map.get(bill.room_id)
            if room is None:
                continue
            updated_row = False
            if water_rate_changed and room.water_rate_cents is None:
                bill.water_rate_cents = building.default_water_rate_cents
                updated_row = True
            if elec_rate_changed and room.electricity_rate_cents is None:
                bill.elec_rate_cents = building.default_electricity_rate_cents
                updated_row = True
            if updated_row:
                recalculate_bill_fields(bill)
                bill.version = int(bill.version) + 1
                db.add(bill)
                synced_count += 1

        if synced_count > 0:
            changes["synced_current_month_unpaid"] = {
                "year": target_year,
                "month": target_month,
                "count": synced_count,
            }

    if changes:
        db.add(building)
        extra = f"（已同步更新 {synced_count} 户未收账单单价）" if synced_count > 0 else ""
        record_audit(
            db,
            user=current_user,
            action="update_building",
            entity_type="building",
            entity_id=building.id,
            building_id=building.id,
            summary=f"更新楼栋「{building.name}」配置{extra}",
            changes=changes,
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(building)

    return building_to_out(db, building, synced_unpaid_bills_count=synced_count)


_ARCHIVE_SUFFIX_RE = re.compile(r"^(.*?)\s*\(已归档\s+\d{8}(?:#\d+)?\)$")


def _strip_archive_suffix(name: str) -> str:
    m = _ARCHIVE_SUFFIX_RE.match(name.strip())
    return m.group(1).strip() if m and m.group(1).strip() else name.strip()


def _make_archived_building_name(db: Session, building: Building) -> str:
    base_name = _strip_archive_suffix(building.name)
    date_tag = date.today().strftime("%Y%m%d")
    candidate = f"{base_name} (已归档 {date_tag})"
    idx = 2
    while (
        db.scalar(
            select(Building.id).where(Building.name == candidate, Building.id != building.id)
        )
        is not None
    ):
        candidate = f"{base_name} (已归档 {date_tag}#{idx})"
        idx += 1
    return candidate


@router.patch("/buildings/{building_id}/archive", response_model=BuildingOut)
def archive_building(
    building_id: int,
    payload: ArchiveToggleRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BuildingOut:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    if not payload.is_archived and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED", "detail": "仅系统管理员可恢复已归档楼栋"},
        )

    if building.is_archived != payload.is_archived:
        old_name = building.name
        building.is_archived = payload.is_archived
        building.archived_at = utcnow() if payload.is_archived else None
        changes: dict = {"is_archived": payload.is_archived}

        if payload.is_archived:
            new_name = _make_archived_building_name(db, building)
            if new_name != old_name:
                building.name = new_name
                changes["name"] = {"old": old_name, "new": new_name}
            summary = f"归档隐藏楼栋「{old_name}」并自动释放原名称（更名为「{building.name}」，历史账单永久保留）"
        else:
            restored_base = _strip_archive_suffix(old_name)
            if restored_base != old_name:
                conflict = db.scalar(
                    select(Building.id).where(
                        Building.name == restored_base, Building.id != building.id
                    )
                )
                if conflict is None:
                    building.name = restored_base
                    changes["name"] = {"old": old_name, "new": restored_base}
            summary = f"恢复显示楼栋「{building.name}」"

        db.add(building)
        record_audit(
            db,
            user=current_user,
            action="archive_building" if payload.is_archived else "restore_building",
            entity_type="building",
            entity_id=building.id,
            building_id=building.id,
            summary=summary,
            changes=changes,
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(building)
    return building_to_out(db, building)


def _make_deleted_building_name(db: Session, building: Building) -> str:
    base_name = _strip_archive_suffix(building.name)
    date_tag = date.today().strftime("%Y%m%d")
    candidate = f"{base_name} (已删除 {date_tag})"
    idx = 2
    while (
        db.scalar(
            select(Building.id).where(Building.name == candidate, Building.id != building.id)
        )
        is not None
    ):
        candidate = f"{base_name} (已删除 {date_tag}#{idx})"
        idx += 1
    return candidate


@router.delete("/buildings/{building_id}")
def soft_delete_building(
    building_id: int,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    building = db.get(Building, building_id)
    if building is None or building.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    old_name = building.name
    now_ts = utcnow()
    new_name = _make_deleted_building_name(db, building)
    building.is_deleted = True
    building.deleted_at = now_ts
    building.is_archived = True
    building.archived_at = building.archived_at or now_ts
    building.name = new_name
    db.add(building)

    child_rooms = db.scalars(select(Room).where(Room.building_id == building.id)).all()
    for rm in child_rooms:
        if not rm.is_deleted:
            rm.is_deleted = True
            rm.deleted_at = now_ts
            rm.is_archived = True
            rm.archived_at = rm.archived_at or now_ts
            db.add(rm)

    record_audit(
        db,
        user=admin,
        action="delete_building",
        entity_type="building",
        entity_id=building.id,
        building_id=building.id,
        summary=f"隐藏删除楼栋「{old_name}」（已从前端隐藏并释放名称，数据库历史记录完整留存）",
        changes={"is_deleted": True, "name": {"old": old_name, "new": new_name}},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {
        "status": "ok",
        "id": building.id,
        "old_name": old_name,
        "stored_name": new_name,
        "message": f"已从界面隐藏删除楼栋「{old_name}」，历史数据在数据库中完整留存",
    }


@router.get("/buildings/{building_id}/rooms", response_model=list[RoomOut])
def list_rooms(
    building_id: int,
    floor: int | None = Query(default=None),
    room_status: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RoomOut]:
    building = db.get(Building, building_id)
    if (
        building is None
        or building.is_deleted
        or (building.is_archived and current_user.role != "admin")
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    effective_include_archived = include_archived and (current_user.role == "admin")
    stmt = select(Room).where(Room.building_id == building_id, Room.is_deleted.is_(False))
    if not effective_include_archived:
        stmt = stmt.where(Room.is_archived.is_(False))
    if floor is not None:
        stmt = stmt.where(Room.floor == floor)
    if room_status in ("vacant", "occupied"):
        stmt = stmt.where(Room.status == room_status)

    rooms = db.scalars(stmt.order_by(Room.sort_order.asc(), Room.id.asc())).all()
    room_ids = [r.id for r in rooms]
    active_leases_map: dict[int, Lease] = {}
    if room_ids:
        leases = db.scalars(
            select(Lease).where(Lease.room_id.in_(room_ids), Lease.is_active.is_(True))
        ).all()
        active_leases_map = {le.room_id: le for le in leases}

    query_text = (q or "").strip().lower()
    result: list[RoomOut] = []
    for room in rooms:
        lease = active_leases_map.get(room.id)
        if query_text:
            rn_match = query_text in room.room_number.lower()
            tn_match = bool(lease and lease.tenant_name and query_text in lease.tenant_name.lower())
            tp_match = bool(lease and lease.tenant_phone and query_text in lease.tenant_phone.lower())
            extra_match = False
            if lease and not (rn_match or tn_match or tp_match):
                for t in parse_lease_tenants(lease):
                    if query_text in t["name"].lower() or query_text in t["phone"].lower():
                        extra_match = True
                        break
            if not (rn_match or tn_match or tp_match or extra_match):
                continue
        result.append(room_to_out(building, room, lease))
    return result


@router.post("/buildings/{building_id}/rooms", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(
    building_id: int,
    payload: RoomCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoomOut:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    rn = payload.room_number.strip()
    dup = db.scalar(
        select(Room).where(Room.building_id == building_id, Room.room_number == rn)
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ROOM_EXISTS", "detail": f"房号 {rn} 在该楼栋中已存在"},
        )

    max_order = db.scalar(
        select(func.max(Room.sort_order)).where(Room.building_id == building_id)
    )
    floor = payload.floor if payload.floor is not None else infer_floor_from_room_number(rn)
    sort_order = payload.sort_order if payload.sort_order is not None else (int(max_order or 0) + 1)

    room = Room(
        building_id=building_id,
        room_number=rn,
        floor=floor,
        sort_order=sort_order,
        status="vacant",
        water_rate_cents=payload.water_rate_cents,
        electricity_rate_cents=payload.electricity_rate_cents,
        last_water_reading_x10=payload.last_water_reading_x10,
        last_electricity_reading_x10=payload.last_electricity_reading_x10,
        notes=payload.notes,
    )
    db.add(room)
    db.flush()

    record_audit(
        db,
        user=current_user,
        action="create_room",
        entity_type="room",
        entity_id=room.id,
        building_id=building.id,
        room_number=rn,
        summary=f"在「{building.name}」新增房间 {rn}",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(room)
    return room_to_out(building, room, None)


@router.post("/rooms/batch", response_model=RoomBatchCreateOut, status_code=status.HTTP_201_CREATED)
def batch_create_rooms(
    payload: RoomBatchCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoomBatchCreateOut:
    building = db.get(Building, payload.building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    existing_numbers = set(
        db.scalars(select(Room.room_number).where(Room.building_id == building.id)).all()
    )
    max_order = int(
        db.scalar(select(func.max(Room.sort_order)).where(Room.building_id == building.id)) or 0
    )

    seen_in_req: set[str] = set()
    cleaned_numbers: list[str] = []
    for raw in payload.room_numbers:
        rn = raw.strip()
        if rn and rn not in seen_in_req:
            seen_in_req.add(rn)
            cleaned_numbers.append(rn)
    cleaned_numbers.sort(key=sort_key_room_number)

    created_rooms: list[Room] = []
    skipped: list[str] = []
    for rn in cleaned_numbers:
        if rn in existing_numbers:
            skipped.append(rn)
            continue
        max_order += 1
        r = Room(
            building_id=building.id,
            room_number=rn,
            floor=infer_floor_from_room_number(rn),
            sort_order=max_order,
            status="vacant",
        )
        db.add(r)
        created_rooms.append(r)

    db.flush()
    if created_rooms:
        record_audit(
            db,
            user=current_user,
            action="batch_create_rooms",
            entity_type="room",
            building_id=building.id,
            summary=f"在「{building.name}」批量新增 {len(created_rooms)} 间房（{created_rooms[0].room_number} ~ {created_rooms[-1].room_number}）",
            changes={"created_count": len(created_rooms), "skipped": skipped},
            ip_address=get_client_ip(request),
        )
    db.commit()
    for r in created_rooms:
        db.refresh(r)

    return RoomBatchCreateOut(
        created_count=len(created_rooms),
        skipped_room_numbers=skipped,
        rooms=[room_to_out(building, r, None) for r in created_rooms],
    )


@router.put("/rooms/{room_id}", response_model=RoomOut)
def update_room(
    room_id: int,
    payload: RoomUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoomOut:
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    building = db.get(Building, room.building_id)
    assert building is not None

    changes: dict = {}
    if payload.room_number is not None:
        rn = payload.room_number.strip()
        if rn != room.room_number:
            dup = db.scalar(
                select(Room).where(
                    Room.building_id == room.building_id,
                    Room.room_number == rn,
                    Room.id != room.id,
                )
            )
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "ROOM_EXISTS", "detail": f"房号 {rn} 已存在"},
                )
            changes["room_number"] = {"old": room.room_number, "new": rn}
            room.room_number = rn

    if payload.floor is not None and payload.floor != room.floor:
        changes["floor"] = {"old": room.floor, "new": payload.floor}
        room.floor = payload.floor

    if payload.sort_order is not None and payload.sort_order != room.sort_order:
        changes["sort_order"] = {"old": room.sort_order, "new": payload.sort_order}
        room.sort_order = payload.sort_order

    if payload.clear_water_rate_override:
        if room.water_rate_cents is not None:
            changes["water_rate_cents"] = {"old": room.water_rate_cents, "new": None}
            room.water_rate_cents = None
    elif payload.water_rate_cents is not None and payload.water_rate_cents != room.water_rate_cents:
        changes["water_rate_cents"] = {"old": room.water_rate_cents, "new": payload.water_rate_cents}
        room.water_rate_cents = payload.water_rate_cents

    if payload.clear_electricity_rate_override:
        if room.electricity_rate_cents is not None:
            changes["electricity_rate_cents"] = {"old": room.electricity_rate_cents, "new": None}
            room.electricity_rate_cents = None
    elif (
        payload.electricity_rate_cents is not None
        and payload.electricity_rate_cents != room.electricity_rate_cents
    ):
        changes["electricity_rate_cents"] = {
            "old": room.electricity_rate_cents,
            "new": payload.electricity_rate_cents,
        }
        room.electricity_rate_cents = payload.electricity_rate_cents

    if payload.last_water_reading_x10 is not None and payload.last_water_reading_x10 != room.last_water_reading_x10:
        changes["last_water_reading_x10"] = {
            "old": room.last_water_reading_x10,
            "new": payload.last_water_reading_x10,
        }
        room.last_water_reading_x10 = payload.last_water_reading_x10

    if (
        payload.last_electricity_reading_x10 is not None
        and payload.last_electricity_reading_x10 != room.last_electricity_reading_x10
    ):
        changes["last_electricity_reading_x10"] = {
            "old": room.last_electricity_reading_x10,
            "new": payload.last_electricity_reading_x10,
        }
        room.last_electricity_reading_x10 = payload.last_electricity_reading_x10

    if payload.notes is not None and payload.notes != room.notes:
        changes["notes"] = {"old": room.notes, "new": payload.notes}
        room.notes = payload.notes

    if changes:
        db.add(room)
        record_audit(
            db,
            user=current_user,
            action="update_room",
            entity_type="room",
            entity_id=room.id,
            building_id=building.id,
            room_number=room.room_number,
            summary=f"更新「{building.name}-{room.room_number}」房间属性",
            changes=changes,
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(room)

    active_lease = db.scalar(
        select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True))
    )
    return room_to_out(building, room, active_lease)


@router.patch("/rooms/{room_id}/archive", response_model=RoomOut)
def archive_room(
    room_id: int,
    payload: ArchiveToggleRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoomOut:
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    building = db.get(Building, room.building_id)
    assert building is not None

    if payload.is_archived:
        if room.status != "vacant":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "ROOM_OCCUPIED", "detail": "出租中的房间不能归档隐藏，请先办理退租"},
            )
    else:
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ADMIN_REQUIRED", "detail": "仅系统管理员可恢复已归档房间"},
            )

    if room.is_archived != payload.is_archived:
        room.is_archived = payload.is_archived
        room.archived_at = utcnow() if payload.is_archived else None
        db.add(room)
        record_audit(
            db,
            user=current_user,
            action="archive_room" if payload.is_archived else "restore_room",
            entity_type="room",
            entity_id=room.id,
            building_id=building.id,
            room_number=room.room_number,
            summary=f"{'归档隐藏空房' if payload.is_archived else '恢复已归档房间'}「{building.name}-{room.room_number}」（历史账单永久保留）",
            changes={"is_archived": payload.is_archived},
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(room)

    active_lease = db.scalar(
        select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True))
    )
    return room_to_out(building, room, active_lease)


@router.delete("/rooms/{room_id}")
def soft_delete_room(
    room_id: int,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    room = db.get(Room, room_id)
    if room is None or room.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    if room.status != "vacant":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ROOM_OCCUPIED", "detail": "出租中的房间不能删除，请先办理退租"},
        )
    building = db.get(Building, room.building_id)
    assert building is not None

    old_rn = room.room_number
    date_tag = date.today().strftime("%Y%m%d")
    candidate = f"{old_rn}_del_{date_tag}"
    idx = 2
    while (
        db.scalar(
            select(Room.id).where(
                Room.building_id == room.building_id,
                Room.room_number == candidate,
                Room.id != room.id,
            )
        )
        is not None
    ):
        candidate = f"{old_rn}_del_{date_tag}_{idx}"
        idx += 1

    now_ts = utcnow()
    room.is_deleted = True
    room.deleted_at = now_ts
    room.is_archived = True
    room.archived_at = room.archived_at or now_ts
    room.room_number = candidate
    db.add(room)

    record_audit(
        db,
        user=admin,
        action="delete_room",
        entity_type="room",
        entity_id=room.id,
        building_id=building.id,
        room_number=old_rn,
        summary=f"隐藏删除房间「{building.name}-{old_rn}」（已从前端隐藏并释放房号，数据库历史记录完整留存）",
        changes={"is_deleted": True, "room_number": {"old": old_rn, "new": candidate}},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {
        "status": "ok",
        "id": room.id,
        "old_room_number": old_rn,
        "message": f"已从界面隐藏删除房间 {old_rn}，历史数据在数据库中完整留存",
    }


@router.get("/rooms/{room_id}/history", response_model=RoomHistoryOut)
def get_room_history(
    room_id: int,
    limit: int = Query(default=12, ge=1, le=36),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoomHistoryOut:
    room = db.get(Room, room_id)
    if room is None or room.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )
    building = db.get(Building, room.building_id)
    if (
        building is None
        or building.is_deleted
        or ((building.is_archived or room.is_archived) and current_user.role != "admin")
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "detail": "房间不存在"},
        )

    active_lease = db.scalar(
        select(Lease).where(Lease.room_id == room.id, Lease.is_active.is_(True))
    )

    bills = db.scalars(
        select(Bill)
        .where(Bill.room_id == room.id)
        .order_by(Bill.year.desc(), Bill.month.desc(), Bill.id.desc())
        .limit(limit)
    ).all()

    logs = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.building_id == building.id,
            AuditLog.room_number == room.room_number,
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(20)
    ).all()

    bill_items = [
        BillBriefOut(
            id=b.id,
            year=b.year,
            month=b.month,
            bill_type=b.bill_type,
            water_start_x10=b.water_start_x10,
            water_end_x10=b.water_end_x10,
            water_usage_x10=b.water_usage_x10,
            water_fee_cents=b.water_fee_cents,
            elec_start_x10=b.elec_start_x10,
            elec_end_x10=b.elec_end_x10,
            elec_usage_x10=b.elec_usage_x10,
            elec_fee_cents=b.elec_fee_cents,
            rent_cents=b.rent_cents,
            other_fees_total_cents=b.other_fees_total_cents,
            adjustment_cents=b.adjustment_cents,
            total_cents=b.total_cents,
            is_paid=b.is_paid,
            notes=b.notes,
        )
        for b in bills
    ]

    log_items = [
        {
            "id": lg.id,
            "user_display_name": lg.user_display_name,
            "action": lg.action,
            "summary": lg.summary,
            "created_at": lg.created_at.isoformat(),
        }
        for lg in logs
    ]

    return RoomHistoryOut(
        room=room_to_out(building, room, active_lease),
        bills=bill_items,
        recent_logs=log_items,
    )
