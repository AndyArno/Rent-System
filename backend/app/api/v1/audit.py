from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_client_ip, get_current_user
from app.models.auth import AuditLog, User, utcnow
from app.models.property import Bill, Building, Lease, Room
from app.schemas.auth import AuditLogOut, AuditLogPageOut
from app.services.audit_service import record_audit
from app.services.billing_engine import (
    apply_tenants_to_lease,
    normalize_tenants_input,
    parse_lease_tenants,
    recalculate_bill_fields,
    serialize_fee_items,
)
from app.services.billing_service import _cascade_next_month

router = APIRouter(prefix="/audit-logs", tags=["audit"])

UNDOABLE_ACTIONS = {
    "update_reading",
    "meter_reset",
    "batch_update_reading",
    "clear_month_readings",
    "update_bill",
    "toggle_paid",
    "batch_toggle_paid",
    "update_lease",
    "archive_room",
    "restore_room",
    "archive_building",
    "restore_building",
}


def _parse_changes(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _get_reverted_log_ids(db: Session) -> set[int]:
    undo_rows = db.scalars(select(AuditLog.changes_json).where(AuditLog.action == "undo")).all()
    reverted: set[int] = set()
    for raw in undo_rows:
        ch = _parse_changes(raw)
        rid = ch.get("reverted_log_id")
        if isinstance(rid, int):
            reverted.add(rid)
    return reverted


def _can_undo_row(row: AuditLog, changes: dict[str, Any], reverted_ids: set[int]) -> tuple[bool, bool]:
    is_reverted = row.id in reverted_ids
    if is_reverted or row.action not in UNDOABLE_ACTIONS:
        return False, is_reverted
    if row.action in ("batch_toggle_paid", "batch_update_reading", "clear_month_readings"):
        items = changes.get("items")
        return isinstance(items, list) and len(items) > 0, False
    if row.entity_id is None:
        return False, False
    return bool(changes), False


@router.get("", response_model=AuditLogPageOut)
def list_audit_logs(
    user_id: int | None = Query(default=None),
    building_id: int | None = Query(default=None),
    room_number: str | None = Query(default=None),
    action: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=200),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditLogPageOut:
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))

    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
        count_stmt = count_stmt.where(AuditLog.user_id == user_id)
    if building_id is not None:
        stmt = stmt.where(AuditLog.building_id == building_id)
        count_stmt = count_stmt.where(AuditLog.building_id == building_id)
    if room_number:
        rn = room_number.strip()
        stmt = stmt.where(AuditLog.room_number.contains(rn))
        count_stmt = count_stmt.where(AuditLog.room_number.contains(rn))
    if action:
        stmt = stmt.where(AuditLog.action == action.strip())
        count_stmt = count_stmt.where(AuditLog.action == action.strip())

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    reverted_ids = _get_reverted_log_ids(db)

    items: list[AuditLogOut] = []
    for row in rows:
        changes = _parse_changes(row.changes_json)
        can_undo, is_reverted = _can_undo_row(row, changes, reverted_ids)
        items.append(
            AuditLogOut(
                id=row.id,
                user_id=row.user_id,
                user_display_name=row.user_display_name,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                building_id=row.building_id,
                room_number=row.room_number,
                summary=row.summary,
                changes=changes,
                ip_address=row.ip_address,
                created_at=row.created_at,
                can_undo=can_undo,
                is_reverted=is_reverted,
            )
        )

    return AuditLogPageOut(items=items, total=total, page=page, page_size=page_size)


@router.get("/actors", response_model=list[dict])
def list_audit_actors(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return all family member display names/ids for AuditLog filter dropdown (available to all roles)."""
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    return [{"id": u.id, "display_name": u.display_name, "username": u.username} for u in users]


def _revert_single_bill_reading_changes(db: Session, bill: Bill, changes: dict[str, Any]) -> None:
    if bill.is_paid:
        room = db.get(Room, bill.room_id)
        rn = room.room_number if room else str(bill.room_id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "BILL_PAID_LOCKED", "detail": f"{rn} 房账单当前已收款锁定，请先取消收款后再撤销"},
        )

    w_end_changed = False
    e_end_changed = False
    if "water_start_x10" in changes and isinstance(changes["water_start_x10"], dict):
        bill.water_start_x10 = changes["water_start_x10"].get("old")
    if "water_meter_reset" in changes and isinstance(changes["water_meter_reset"], dict):
        bill.water_meter_reset = bool(changes["water_meter_reset"].get("old"))
    if "water_end_x10" in changes and isinstance(changes["water_end_x10"], dict):
        bill.water_end_x10 = changes["water_end_x10"].get("old")
        w_end_changed = True
    if "elec_start_x10" in changes and isinstance(changes["elec_start_x10"], dict):
        bill.elec_start_x10 = changes["elec_start_x10"].get("old")
    if "elec_meter_reset" in changes and isinstance(changes["elec_meter_reset"], dict):
        bill.elec_meter_reset = bool(changes["elec_meter_reset"].get("old"))
    if "elec_end_x10" in changes and isinstance(changes["elec_end_x10"], dict):
        bill.elec_end_x10 = changes["elec_end_x10"].get("old")
        e_end_changed = True
    if "notes" in changes and isinstance(changes["notes"], dict):
        bill.notes = changes["notes"].get("old")
    if "bill_type" in changes and isinstance(changes["bill_type"], dict):
        old_bt = changes["bill_type"].get("old")
        if old_bt:
            bill.bill_type = str(old_bt)

    recalculate_bill_fields(bill)
    bill.version = int(bill.version) + 1
    db.add(bill)
    db.flush()

    room = db.get(Room, bill.room_id)
    if room is not None and (w_end_changed or e_end_changed):
        _cascade_next_month(
            db,
            room,
            bill.year,
            bill.month,
            water_changed=w_end_changed,
            new_water_end_x10=bill.water_end_x10,
            elec_changed=e_end_changed,
            new_elec_end_x10=bill.elec_end_x10,
        )


@router.post("/{log_id}/undo")
def undo_audit_log(
    log_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    orig = db.get(AuditLog, log_id)
    if orig is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AUDIT_NOT_FOUND", "detail": "操作记录不存在"},
        )

    reverted_ids = _get_reverted_log_ids(db)
    changes = _parse_changes(orig.changes_json)
    can_undo, is_reverted = _can_undo_row(orig, changes, reverted_ids)
    if is_reverted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_REVERTED", "detail": "该条操作记录已被撤销过，请勿重复撤销"},
        )
    if not can_undo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "UNDO_NOT_SUPPORTED", "detail": "该类型的操作不支持一键撤销"},
        )

    action = orig.action

    if action in ("update_reading", "meter_reset"):
        bill = db.get(Bill, orig.entity_id)
        if bill is None:
            raise HTTPException(status_code=404, detail={"code": "BILL_NOT_FOUND", "detail": "关联账单不存在"})
        _revert_single_bill_reading_changes(db, bill, changes)

    elif action in ("batch_update_reading", "clear_month_readings"):
        for item in changes.get("items", []):
            bill = db.get(Bill, item.get("bill_id"))
            if bill is not None:
                _revert_single_bill_reading_changes(db, bill, item.get("changes") or {})

    elif action == "update_bill":
        bill = db.get(Bill, orig.entity_id)
        if bill is None:
            raise HTTPException(status_code=404, detail={"code": "BILL_NOT_FOUND", "detail": "关联账单不存在"})
        if bill.is_paid:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "BILL_PAID_LOCKED", "detail": "该账单当前已收款锁定，请先取消收款后再撤销"},
            )
        if "rent_cents" in changes and isinstance(changes["rent_cents"], dict):
            bill.rent_cents = int(changes["rent_cents"].get("old") or 0)
        if "fee_items" in changes and isinstance(changes["fee_items"], dict):
            bill.fee_items_json = serialize_fee_items(changes["fee_items"].get("old") or {})
        if "adjustment_cents" in changes and isinstance(changes["adjustment_cents"], dict):
            bill.adjustment_cents = int(changes["adjustment_cents"].get("old") or 0)
        if "notes" in changes and isinstance(changes["notes"], dict):
            bill.notes = changes["notes"].get("old")
        if "bill_type" in changes and isinstance(changes["bill_type"], dict):
            bill.bill_type = str(changes["bill_type"].get("old") or "monthly")
        recalculate_bill_fields(bill)
        bill.version = int(bill.version) + 1
        db.add(bill)

    elif action == "toggle_paid":
        bill = db.get(Bill, orig.entity_id)
        if bill is None:
            raise HTTPException(status_code=404, detail={"code": "BILL_NOT_FOUND", "detail": "关联账单不存在"})
        old_paid = bool((changes.get("is_paid") or {}).get("old"))
        bill.is_paid = old_paid
        bill.paid_at = utcnow() if old_paid else None
        bill.paid_by_user_id = current_user.id if old_paid else None
        bill.version = int(bill.version) + 1
        db.add(bill)

    elif action == "batch_toggle_paid":
        for item in changes.get("items", []):
            bill = db.get(Bill, item.get("bill_id"))
            if bill is None:
                continue
            old_paid = bool(item.get("old_is_paid"))
            bill.is_paid = old_paid
            bill.paid_at = utcnow() if old_paid else None
            bill.paid_by_user_id = current_user.id if old_paid else None
            bill.version = int(bill.version) + 1
            db.add(bill)

    elif action == "update_lease":
        lease = db.get(Lease, orig.entity_id)
        if lease is None:
            raise HTTPException(status_code=404, detail={"code": "LEASE_NOT_FOUND", "detail": "关联租约不存在"})
        if "tenants" in changes and isinstance(changes["tenants"], dict):
            old_redacted = changes["tenants"].get("old") or []
            current_tenants = parse_lease_tenants(lease)
            restored = normalize_tenants_input(
                [
                    {
                        "uid": t.get("uid"),
                        "name": t.get("name"),
                        "phone": t.get("phone"),
                        "id_card": None,
                    }
                    for t in old_redacted
                    if isinstance(t, dict)
                ],
                existing=current_tenants,
            )
            apply_tenants_to_lease(lease, restored)
        else:
            for field_name in ("tenant_name", "tenant_phone", "notes"):
                if field_name in changes and isinstance(changes[field_name], dict):
                    setattr(lease, field_name, changes[field_name].get("old"))
        if "notes" in changes and isinstance(changes["notes"], dict):
            lease.notes = changes["notes"].get("old")
        for int_field in ("rent_cents", "deposit_cents", "initial_water_reading_x10", "initial_elec_reading_x10"):
            if int_field in changes and isinstance(changes[int_field], dict):
                setattr(lease, int_field, int(changes[int_field].get("old") or 0))
        if "fixed_fees" in changes and isinstance(changes["fixed_fees"], dict):
            lease.fixed_fees_json = serialize_fee_items(changes["fixed_fees"].get("old") or {})
        lease.version = int(lease.version) + 1
        db.add(lease)

    elif action in ("archive_room", "restore_room"):
        room = db.get(Room, orig.entity_id)
        if room is None:
            raise HTTPException(status_code=404, detail={"code": "ROOM_NOT_FOUND", "detail": "关联房间不存在"})
        prev_archived = not bool(changes.get("is_archived"))
        room.is_archived = prev_archived
        room.archived_at = utcnow() if prev_archived else None
        db.add(room)

    elif action in ("archive_building", "restore_building"):
        if current_user.role != "admin":
            raise HTTPException(status_code=403, detail={"code": "ADMIN_REQUIRED", "detail": "仅管理员可撤销楼栋归档操作"})
        building = db.get(Building, orig.entity_id)
        if building is None:
            raise HTTPException(status_code=404, detail={"code": "BUILDING_NOT_FOUND", "detail": "关联楼栋不存在"})
        prev_archived = not bool(changes.get("is_archived"))
        building.is_archived = prev_archived
        building.archived_at = utcnow() if prev_archived else None
        db.add(building)

    record_audit(
        db,
        user=current_user,
        action="undo",
        entity_type=orig.entity_type,
        entity_id=orig.entity_id,
        building_id=orig.building_id,
        room_number=orig.room_number,
        summary=f"撤销了【{orig.user_display_name}】的操作：{orig.summary}",
        changes={"reverted_log_id": orig.id, "reverted_action": orig.action},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"status": "ok", "reverted_log_id": orig.id, "message": "已成功撤销该操作并恢复原值"}
