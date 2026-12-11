from __future__ import annotations

import csv
import io
import json
from typing import Literal
from urllib.parse import quote

import openpyxl
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.formatting import parse_reading_to_x10
from app.core.security import (
    get_client_ip,
    get_current_user,
    read_upload_bounded,
    require_admin,
    verify_safe_xlsx_zip,
)
from app.models.auth import User
from app.models.property import Bill, Building, Room
from app.schemas.billing import BatchReadingsRequest, ReadingItemIn
from app.services.billing_service import batch_update_readings, get_monthly_sheet
from app.services.excel_export import generate_excel_export
from app.services.excel_migration import build_migration_preview, commit_migration

router = APIRouter(prefix="/excel", tags=["excel"])

MAX_EXCEL_BYTES = 20 * 1024 * 1024


@router.post("/migrate-preview")
async def migrate_preview(
    file: UploadFile = File(...),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    content = await read_upload_bounded(file, MAX_EXCEL_BYTES, label="Excel 文件")
    verify_safe_xlsx_zip(content)
    try:
        return build_migration_preview(db, content, file.filename or "workbook.xlsx")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EXCEL_PARSE_ERROR", "detail": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EXCEL_PARSE_ERROR", "detail": f"无法解析该 Excel 文件：{exc}"},
        ) from exc


@router.post("/migrate-commit")
async def migrate_commit(
    request: Request,
    file: UploadFile = File(...),
    selected_sheets: str = Form(...),
    conflict_mode: str = Form(default="skip"),
    building_name: str | None = Form(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    if conflict_mode not in ("skip", "overwrite"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CONFLICT_MODE", "detail": "冲突策略仅支持 skip 或 overwrite"},
        )

    try:
        sheet_list = json.loads(selected_sheets)
        if not isinstance(sheet_list, list) or not all(isinstance(x, str) for x in sheet_list):
            raise ValueError("selected_sheets must be a JSON string array")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SELECTED_SHEETS", "detail": f"selected_sheets 参数格式错误：{exc}"},
        ) from exc

    content = await read_upload_bounded(file, MAX_EXCEL_BYTES, label="Excel 文件")
    verify_safe_xlsx_zip(content)

    try:
        return commit_migration(
            db,
            content=content,
            filename=file.filename or "workbook.xlsx",
            selected_sheets=sheet_list,
            conflict_mode=conflict_mode,
            user=admin,
            ip_address=get_client_ip(request),
            building_name_override=building_name,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MIGRATE_ERROR", "detail": str(exc)},
        ) from exc


def _detect_reading_columns(header: list[str]) -> tuple[int, int | None, int | None]:
    room_col = next(
        (i for i, h in enumerate(header) if "房" in h or h.lower() in ("room", "room_number")),
        0,
    )

    def _find_water() -> int | None:
        for i, h in enumerate(header):
            hl = h.lower()
            if any(k in h for k in ("本月水", "月初水", "水表", "水读数")) or hl in ("water", "water_end", "water_reading"):
                if "上月" not in h and "上期" not in h:
                    return i
        for i, h in enumerate(header):
            if "水" in h and not any(k in h for k in ("上月", "上期", "水费", "总计", "用量", "单价", "卫生")):
                return i
        return 1 if len(header) > 1 else None

    def _find_elec() -> int | None:
        for i, h in enumerate(header):
            hl = h.lower()
            if any(k in h for k in ("本月电", "月初电", "电表", "电读数")) or hl in ("elec", "electricity", "elec_end", "elec_reading"):
                if "上月" not in h and "上期" not in h and "电梯" not in h:
                    return i
        for i, h in enumerate(header):
            if "电" in h and not any(k in h for k in ("电梯", "上月", "上期", "电费", "总计", "用量", "单价")):
                return i
        return 2 if len(header) > 2 else None

    return room_col, _find_water(), _find_elec()


def _parse_readings_upload(
    content: bytes,
    filename: str,
    *,
    year: int,
    month: int,
) -> tuple[list[tuple[str, int | None, int | None]], list[str]]:
    fname = (filename or "").lower()
    raw_rows: list[list] = []
    if fname.endswith(".csv"):
        text_content = content.decode("utf-8-sig", errors="replace")
        raw_rows = list(csv.reader(io.StringIO(text_content)))
    else:
        verify_safe_xlsx_zip(content)
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_FILE", "detail": f"无法解析上传的表格文件：{exc}"},
            ) from exc
        target_sheet_name = f"{year}.{month}"
        ws = wb[target_sheet_name] if target_sheet_name in wb.sheetnames else wb.active
        for r in ws.iter_rows(values_only=True):
            raw_rows.append(list(r))

    if len(raw_rows) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_TABLE", "detail": "文件中未读取到有效数据行"},
        )

    header = [str(c or "").strip() for c in raw_rows[0]]
    room_col, water_col, elec_col = _detect_reading_columns(header)

    parsed: list[tuple[str, int | None, int | None]] = []
    for row in raw_rows[1:]:
        if room_col >= len(row) or row[room_col] is None:
            continue
        raw_rn = row[room_col]
        rn = str(int(raw_rn)) if isinstance(raw_rn, float) and raw_rn.is_integer() else str(raw_rn).strip()
        if not rn or rn in ("房间号", "房号", "总计", "合计"):
            continue
        w_val = parse_reading_to_x10(row[water_col]) if (water_col is not None and water_col < len(row)) else None
        e_val = parse_reading_to_x10(row[elec_col]) if (elec_col is not None and elec_col < len(row)) else None
        if w_val is None and e_val is None:
            continue
        parsed.append((rn, w_val, e_val))

    return parsed, header


@router.post("/import-readings-preview")
async def preview_import_monthly_readings(
    file: UploadFile = File(...),
    building_id: int = Form(...),
    year: int = Form(...),
    month: int = Form(...),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    content = await read_upload_bounded(file, MAX_EXCEL_BYTES, label="读数表格文件")

    parsed_rows, _header = _parse_readings_upload(
        content,
        file.filename or "readings.xlsx",
        year=year,
        month=month,
    )
    sheet = get_monthly_sheet(db, building_id, year, month, include_vacant=True)
    row_by_room = {r.room_number: r for r in sheet.rows}

    # Deduplicate by room number (last row in file wins if duplicated)
    dedup: dict[str, tuple[int | None, int | None]] = {}
    skipped_unknown: list[str] = []
    for rn, w_val, e_val in parsed_rows:
        if rn not in row_by_room:
            if rn not in skipped_unknown:
                skipped_unknown.append(rn)
            continue
        prev_w, prev_e = dedup.get(rn, (None, None))
        dedup[rn] = (
            w_val if w_val is not None else prev_w,
            e_val if e_val is not None else prev_e,
        )

    items: list[dict] = []
    skipped_paid: list[str] = []
    changed_count = 0
    unchanged_count = 0

    for rn, (w_val, e_val) in dedup.items():
        r = row_by_room[rn]
        water_changed = w_val is not None and w_val != r.water_end_x10
        elec_changed = e_val is not None and e_val != r.elec_end_x10
        has_change = water_changed or elec_changed

        warnings: list[str] = []
        if r.is_paid:
            warnings.append("该房本月已收款锁定，不可覆盖")
            skipped_paid.append(rn)
        if sheet.month_mode == "future_readonly":
            warnings.append("远期未来月份仅只读，不可写入")

        if w_val is not None and r.water_start_x10 is not None:
            wu = w_val - r.water_start_x10
            if wu < 0:
                warnings.append("导入水表小于上月（倒挂）")
            elif wu > sheet.water_warn_threshold_x10:
                warnings.append(f"用水量 {wu/10:g} 吨偏高")

        if e_val is not None and r.elec_start_x10 is not None:
            eu = e_val - r.elec_start_x10
            if eu < 0:
                warnings.append("导入电表小于上月（倒挂）")
            elif eu > sheet.elec_warn_threshold_x10:
                warnings.append(f"用电量 {eu/10:g} 度偏高")

        if has_change:
            changed_count += 1
        else:
            unchanged_count += 1

        items.append(
            {
                "room_id": r.room_id,
                "room_number": r.room_number,
                "tenant_name": r.tenant_name,
                "bill_type": r.bill_type,
                "version": r.version,
                "is_paid_locked": r.is_paid,
                "water_start_x10": r.water_start_x10,
                "current_water_end_x10": r.water_end_x10,
                "imported_water_end_x10": w_val,
                "water_changed": water_changed,
                "elec_start_x10": r.elec_start_x10,
                "current_elec_end_x10": r.elec_end_x10,
                "imported_elec_end_x10": e_val,
                "elec_changed": elec_changed,
                "has_change": has_change,
                "warnings": warnings,
                "selected": has_change and (not r.is_paid) and sheet.month_mode != "future_readonly",
            }
        )

    # Sort: warnings/changes first, then unchanged, keeping natural room order
    room_order = {r.room_number: idx for idx, r in enumerate(sheet.rows)}
    items.sort(
        key=lambda x: (
            0 if (x["warnings"] and not x["is_paid_locked"]) else (1 if x["has_change"] else 2),
            room_order.get(x["room_number"], 999999),
        )
    )

    return {
        "filename": file.filename or "readings",
        "building_name": sheet.building_name,
        "year": year,
        "month": month,
        "month_mode": sheet.month_mode,
        "items": items,
        "matched_count": len(items),
        "changed_count": changed_count,
        "unchanged_count": unchanged_count,
        "skipped_paid_rooms": skipped_paid,
        "skipped_unknown_rooms": skipped_unknown,
    }


@router.post("/import-readings")
async def import_monthly_readings(
    request: Request,
    file: UploadFile = File(...),
    building_id: int = Form(...),
    year: int = Form(...),
    month: int = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BUILDING_NOT_FOUND", "detail": "楼栋不存在"},
        )

    content = await read_upload_bounded(file, MAX_EXCEL_BYTES, label="读数表格文件")

    parsed_rows, _header = _parse_readings_upload(
        content,
        file.filename or "readings.xlsx",
        year=year,
        month=month,
    )

    rooms_by_num = {
        r.room_number: r
        for r in db.scalars(
            select(Room).where(Room.building_id == building_id, Room.is_archived.is_(False))
        ).all()
    }
    paid_room_ids = set(
        db.scalars(
            select(Bill.room_id).where(
                Bill.building_id == building_id,
                Bill.year == year,
                Bill.month == month,
                Bill.bill_type == "monthly",
                Bill.is_paid.is_(True),
            )
        ).all()
    )

    items_to_update: list[ReadingItemIn] = []
    skipped_paid: list[str] = []
    skipped_unknown: list[str] = []

    for rn, w_val, e_val in parsed_rows:
        room = rooms_by_num.get(rn)
        if room is None:
            skipped_unknown.append(rn)
            continue
        if room.id in paid_room_ids:
            skipped_paid.append(rn)
            continue

        kwargs: dict = {"room_id": room.id}
        if w_val is not None:
            kwargs["water_end_x10"] = w_val
        if e_val is not None:
            kwargs["elec_end_x10"] = e_val
        items_to_update.append(ReadingItemIn(**kwargs))

    updated_count = 0
    cascade_notices: list[dict] = []
    if items_to_update:
        res = batch_update_readings(
            db,
            BatchReadingsRequest(
                building_id=building_id,
                year=year,
                month=month,
                items=items_to_update,
            ),
            current_user,
            get_client_ip(request),
        )
        updated_count = res.updated_count
        cascade_notices = res.cascade_notices

    return {
        "updated_count": updated_count,
        "skipped_paid_rooms": skipped_paid,
        "skipped_unknown_rooms": skipped_unknown,
        "cascade_notices": cascade_notices,
    }


@router.get("/export")
def export_excel(
    building_id: int = Query(...),
    year: int = Query(..., ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    mode: Literal["monthly_summary", "monthly_slips", "yearly_workbook"] = Query(default="monthly_slips"),
    include_vacant: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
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
    try:
        data, filename = generate_excel_export(
            db,
            building_id=building_id,
            year=year,
            month=month,
            mode=mode,
            include_vacant=include_vacant,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EXPORT_ERROR", "detail": str(exc)},
        ) from exc

    encoded = quote(filename)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=\"rent-export.xlsx\"; filename*=UTF-8''{encoded}",
        },
    )
