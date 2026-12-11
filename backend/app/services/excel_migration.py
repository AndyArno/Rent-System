from __future__ import annotations

import io
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import openpyxl
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.formatting import (
    calc_utility_fee_cents,
    parse_reading_to_x10,
    parse_yuan_to_cents,
)
from app.core.security import verify_safe_xlsx_zip
from app.models.auth import User
from app.models.property import Bill, Building, Lease, Room
from app.services.audit_service import record_audit
from app.services.billing_engine import (
    infer_floor_from_room_number,
    recalculate_bill_fields,
    serialize_fee_items,
)

SHEET_YM_RE = re.compile(r"^\s*(\d{4})\.(\d{1,2})\s*$")
RATE_MUL_RE = re.compile(r"\*\s*([0-9]+(?:\.[0-9]+)?)")


def clean_building_name_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    # Remove trailing year like 2025, 2026, 2027 and extra spaces
    stem = re.sub(r"\s*20\d{2}\s*$", "", stem)
    cleaned = re.sub(r"\s+", " ", stem).strip()
    return cleaned or "未命名楼栋"


def _is_formula(val: Any) -> bool:
    return isinstance(val, str) and val.strip().startswith("=")


def _is_numeric(val: Any) -> bool:
    if isinstance(val, bool) or val is None:
        return False
    if isinstance(val, (int, float)):
        return True
    if isinstance(val, str):
        s = val.strip()
        if not s or s.startswith("="):
            return False
        try:
            float(s)
            return True
        except ValueError:
            return False
    return False


def _prev_month(year: int, month: int) -> tuple[int, int]:
    if month == 1:
        return year - 1, 12
    return year, month - 1


@dataclass
class ParsedRow:
    room_number: str
    sort_order: int
    rent_cents: int
    fee_items: dict[str, int]
    water_start_x10: int | None
    water_end_x10: int | None
    elec_start_x10: int | None
    elec_end_x10: int | None
    water_start_manual: bool
    elec_start_manual: bool
    water_rate_cents: int
    elec_rate_cents: int
    cached_total_cents: int | None
    adjustment_cents: int = 0
    water_meter_reset: bool = False
    elec_meter_reset: bool = False
    seamless_turnover: bool = False
    has_activity: bool = False
    is_occupied: bool = False
    note: str | None = None


@dataclass
class ParsedSheet:
    sheet_name: str
    year: int
    month: int
    water_rate_cents: int
    elec_rate_cents: int
    rows: list[ParsedRow] = field(default_factory=list)
    occupied_count: int = 0
    readings_filled_count: int = 0
    nonzero_readings_count: int = 0
    exact_total_cents: int = 0
    expected_excel_sum_cents: int | None = None
    is_preload_sheet: bool = False
    default_selected: bool = True
    note: str = ""


@dataclass
class ParsedWorkbook:
    building_name: str
    fee_names: list[str]
    room_numbers: list[str]
    ignored_sheets: list[str]
    sheets: list[ParsedSheet]
    warnings: list[str]
    reading_categories: dict[str, int]


def _extract_rate_from_formula(formula_val: Any) -> int | None:
    if not _is_formula(formula_val):
        return None
    m = RATE_MUL_RE.search(str(formula_val))
    if not m:
        return None
    return parse_yuan_to_cents(m.group(1))


INVALID_ROOM_CHARS_RE = re.compile(r"[=。＋+*（）()：:，,、元]")


def _is_valid_room_number(rn: str) -> bool:
    if not rn or len(rn) > 12:
        return False
    if rn in ("房间号", "房号", "总计", "合计", "小计"):
        return False
    if INVALID_ROOM_CHARS_RE.search(rn):
        return False
    return True


def _detect_sheet_columns(ws_v: Any) -> dict[str, Any]:
    """Detect column indices dynamically from Row 1 headers (supports 13-col, 14-col, etc.)."""
    max_col = min(20, max(14, ws_v.max_column or 14))
    headers: dict[int, str] = {}
    for c in range(1, max_col + 1):
        v = ws_v.cell(1, c).value
        if v is not None:
            s = str(v).strip()
            if s:
                headers[c] = s

    water_usage_col = next((c for c, h in headers.items() if "水总计" in h or "用水" in h), None)
    water_fee_col = next((c for c, h in headers.items() if h == "水费" or ("水费" in h)), None)
    elec_usage_col = next((c for c, h in headers.items() if "电总计" in h or "用电" in h), None)
    elec_fee_col = next((c for c, h in headers.items() if h == "电费" or ("电费" in h)), None)
    total_col = next((c for c, h in headers.items() if "房租总计" in h), None)
    if total_col is None:
        total_col = next(
            (
                c
                for c, h in headers.items()
                if c >= 10 and ("总计" in h or "合计" in h) and ("水" not in h) and ("电" not in h)
            ),
            None,
        )

    if water_usage_col is not None:
        water_end_col = water_usage_col - 2
        water_start_col = water_usage_col - 1
        if water_fee_col is None:
            water_fee_col = water_usage_col + 1
    else:
        water_end_col, water_start_col, water_fee_col = 6, 7, 9

    if elec_usage_col is not None:
        elec_end_col = elec_usage_col - 2
        elec_start_col = elec_usage_col - 1
        if elec_fee_col is None:
            elec_fee_col = elec_usage_col + 1
    else:
        elec_end_col, elec_start_col, elec_fee_col = 10, 11, 13

    if total_col is None:
        total_col = elec_fee_col + 1

    fee_cols: list[tuple[int, str]] = []
    for c in range(3, water_end_col):
        h = headers.get(c, "")
        if h and "初水" not in h and "初电" not in h:
            fee_cols.append((c, h))

    return {
        "fee_cols": fee_cols,
        "water_end_col": water_end_col,
        "water_start_col": water_start_col,
        "water_fee_col": water_fee_col,
        "elec_end_col": elec_end_col,
        "elec_start_col": elec_start_col,
        "elec_fee_col": elec_fee_col,
        "total_col": total_col,
    }


def parse_native_excel_bytes(content: bytes, filename: str) -> ParsedWorkbook:
    verify_safe_xlsx_zip(content)
    wb_f = openpyxl.load_workbook(io.BytesIO(content), data_only=False)
    wb_v = openpyxl.load_workbook(io.BytesIO(content), data_only=True)

    building_name = clean_building_name_from_filename(filename)

    matched_sheets: list[tuple[int, int, str]] = []
    ignored_sheets: list[str] = []
    for sname in wb_f.sheetnames:
        m = SHEET_YM_RE.match(sname)
        if not m:
            ignored_sheets.append(sname)
            continue
        yr, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            matched_sheets.append((yr, mo, sname))
        else:
            ignored_sheets.append(sname)

    if not matched_sheets:
        raise ValueError("未在 Excel 中找到标准 YYYY.M 格式的月份工作表（如 2026.1）")

    matched_sheets.sort(key=lambda x: (x[0], x[1]))

    # Detect dynamic fee column names from the first valid sheet
    first_layout = _detect_sheet_columns(wb_v[matched_sheets[0][2]])
    fee_names: list[str] = [name for _, name in first_layout["fee_cols"]]

    warnings: list[str] = []
    all_rooms_ordered: list[str] = []
    seen_rooms: set[str] = set()
    parsed_sheets: list[ParsedSheet] = []

    for year, month, sname in matched_sheets:
        ws_f = wb_f[sname]
        ws_v = wb_v[sname]
        layout = _detect_sheet_columns(ws_v)
        fee_cols = layout["fee_cols"]
        for _, fn in fee_cols:
            if fn not in fee_names:
                fee_names.append(fn)

        w_end_col = layout["water_end_col"]
        w_start_col = layout["water_start_col"]
        w_fee_col = layout["water_fee_col"]
        e_end_col = layout["elec_end_col"]
        e_start_col = layout["elec_start_col"]
        e_fee_col = layout["elec_fee_col"]
        total_col = layout["total_col"]

        # Locate summary row (containing =SUM(...) in total_col or '总计'/'合计' in col A)
        sum_row_idx: int | None = None
        expected_sum_cents: int | None = None
        for r in range(2, ws_f.max_row + 1):
            nf = ws_f.cell(r, total_col).value
            c1 = ws_v.cell(r, 1).value
            c1_str = str(c1).strip() if c1 is not None else ""
            if (isinstance(nf, str) and "SUM(" in nf.upper()) or c1_str in ("总计", "合计"):
                sum_row_idx = r
                nv = ws_v.cell(r, total_col).value
                if _is_numeric(nv):
                    expected_sum_cents = parse_yuan_to_cents(nv)
                break

        data_end_row = (sum_row_idx - 1) if sum_row_idx is not None else ws_f.max_row

        # Determine dominant water & electricity rate for this sheet from formulas
        water_rates: Counter[int] = Counter()
        elec_rates: Counter[int] = Counter()
        for r in range(2, data_end_row + 1, 2):
            wr = _extract_rate_from_formula(ws_f.cell(r, w_fee_col).value)
            er = _extract_rate_from_formula(ws_f.cell(r, e_fee_col).value)
            if wr is not None:
                water_rates[wr] += 1
            if er is not None:
                elec_rates[er] += 1
        sheet_water_rate = water_rates.most_common(1)[0][0] if water_rates else 500
        sheet_elec_rate = elec_rates.most_common(1)[0][0] if elec_rates else 120

        rows: list[ParsedRow] = []
        occupied_count = 0
        readings_filled_count = 0
        nonzero_readings_count = 0
        sort_idx = 0

        for r in range(2, data_end_row + 1, 2):
            raw_rn = ws_v.cell(r, 1).value
            if raw_rn is None:
                raw_rn = ws_f.cell(r, 1).value
            if raw_rn is None or _is_formula(raw_rn):
                continue
            rn = str(int(raw_rn)) if isinstance(raw_rn, float) and raw_rn.is_integer() else str(raw_rn).strip()
            if not _is_valid_room_number(rn):
                continue

            sort_idx += 1
            if rn not in seen_rooms:
                seen_rooms.add(rn)
                all_rooms_ordered.append(rn)

            rent_val = ws_v.cell(r, 2).value
            rent_cents = parse_yuan_to_cents(rent_val) if _is_numeric(rent_val) else 0

            fee_items: dict[str, int] = {}
            for col_idx, fname in fee_cols:
                fv = ws_v.cell(r, col_idx).value
                if _is_numeric(fv):
                    fc = parse_yuan_to_cents(fv)
                    if fc != 0:
                        fee_items[fname] = fc

            f_val = ws_v.cell(r, w_end_col).value
            g_val = ws_v.cell(r, w_start_col).value
            g_raw = ws_f.cell(r, w_start_col).value
            j_val = ws_v.cell(r, e_end_col).value
            k_val = ws_v.cell(r, e_start_col).value
            k_raw = ws_f.cell(r, e_start_col).value

            water_end_x10 = parse_reading_to_x10(f_val) if _is_numeric(f_val) else None
            water_start_x10 = parse_reading_to_x10(g_val) if _is_numeric(g_val) else None
            elec_end_x10 = parse_reading_to_x10(j_val) if _is_numeric(j_val) else None
            elec_start_x10 = parse_reading_to_x10(k_val) if _is_numeric(k_val) else None

            water_start_manual = (not _is_formula(g_raw)) and _is_numeric(g_raw)
            elec_start_manual = (not _is_formula(k_raw)) and _is_numeric(k_raw)

            row_water_rate = _extract_rate_from_formula(ws_f.cell(r, w_fee_col).value) or sheet_water_rate
            row_elec_rate = _extract_rate_from_formula(ws_f.cell(r, e_fee_col).value) or sheet_elec_rate

            n_val = ws_v.cell(r, total_col).value
            cached_total_cents = parse_yuan_to_cents(n_val) if _is_numeric(n_val) else None

            has_reading = water_end_x10 is not None or elec_end_x10 is not None
            if has_reading:
                readings_filled_count += 1
                if (water_end_x10 is not None and water_end_x10 > 0) or (
                    elec_end_x10 is not None and elec_end_x10 > 0
                ):
                    nonzero_readings_count += 1

            is_occupied = rent_cents > 0 or bool(fee_items)
            if is_occupied:
                occupied_count += 1

            has_activity = is_occupied or has_reading or (cached_total_cents not in (None, 0))

            rows.append(
                ParsedRow(
                    room_number=rn,
                    sort_order=sort_idx,
                    rent_cents=rent_cents,
                    fee_items=fee_items,
                    water_start_x10=water_start_x10,
                    water_end_x10=water_end_x10,
                    elec_start_x10=elec_start_x10,
                    elec_end_x10=elec_end_x10,
                    water_start_manual=water_start_manual,
                    elec_start_manual=elec_start_manual,
                    water_rate_cents=row_water_rate,
                    elec_rate_cents=row_elec_rate,
                    cached_total_cents=cached_total_cents,
                    has_activity=has_activity,
                    is_occupied=is_occupied,
                )
            )

        parsed_sheets.append(
            ParsedSheet(
                sheet_name=sname,
                year=year,
                month=month,
                water_rate_cents=sheet_water_rate,
                elec_rate_cents=sheet_elec_rate,
                rows=rows,
                occupied_count=occupied_count,
                readings_filled_count=readings_filled_count,
                nonzero_readings_count=nonzero_readings_count,
                expected_excel_sum_cents=expected_sum_cents,
            )
        )

    # Decide default_selected & preload sheet flag
    any_recorded_sheet = any(sh.nonzero_readings_count >= 2 for sh in parsed_sheets)
    for idx, sh in enumerate(parsed_sheets):
        if sh.nonzero_readings_count >= 2:
            sh.default_selected = True
            sh.is_preload_sheet = False
        elif not any_recorded_sheet and idx == 0 and sh.occupied_count > 0:
            # New-year initial preload sheet (e.g. 2027.1 with prior Dec readings & rents)
            sh.default_selected = True
            sh.is_preload_sheet = True
            sh.note = "新年度起算预置页（仅初始化在租配置与上年表底，不写入空读数假负数）"
        else:
            sh.default_selected = False
            sh.is_preload_sheet = False
            if sh.readings_filled_count == 0:
                sh.note = "未抄表空白页（已自动取消勾选）"
            elif sh.nonzero_readings_count == 0:
                sh.note = f"仅含 {sh.readings_filled_count} 户孤立 0 读数残表（已自动取消勾选）"
            else:
                sh.note = f"仅填 {sh.readings_filled_count} 户读数（已自动取消勾选）"

    # Second pass: 4-way start-reading classification (months 2~12) & broken-formula reconciliation
    reading_categories = {
        "same_as_prev": 0,
        "new_tenant_or_turnover": 0,
        "meter_reset_zero": 0,
        "manual_baseline_edit": 0,
    }
    prev_sheet_rows: dict[str, ParsedRow] = {}

    for sh_idx, sh in enumerate(parsed_sheets):
        sheet_total = 0
        for row in sh.rows:
            prev = prev_sheet_rows.get(row.room_number) if sh_idx > 0 else None

            # Classify manual G/K start readings on sheets 2..12
            if sh_idx > 0 and prev is not None and not sh.is_preload_sheet:
                w_manual = row.water_start_manual and row.water_start_x10 is not None
                e_manual = row.elec_start_manual and row.elec_start_x10 is not None

                w_same = w_manual and prev.water_end_x10 is not None and row.water_start_x10 == prev.water_end_x10
                e_same = e_manual and prev.elec_end_x10 is not None and row.elec_start_x10 == prev.elec_end_x10

                if w_same:
                    reading_categories["same_as_prev"] += 1
                if e_same:
                    reading_categories["same_as_prev"] += 1

                w_diff_manual = w_manual and not w_same
                e_diff_manual = e_manual and not e_same

                if w_diff_manual or e_diff_manual:
                    prev_vacant = (not prev.is_occupied) and (prev.water_end_x10 is None and prev.elec_end_x10 is None)
                    # Seamless mid-month tenant turnover: previous month had rent, AND both G & K jumped above prev F & J
                    seamless = (
                        prev.is_occupied
                        and w_diff_manual
                        and e_diff_manual
                        and prev.water_end_x10 is not None
                        and prev.elec_end_x10 is not None
                        and row.water_start_x10 is not None
                        and row.elec_start_x10 is not None
                        and row.water_start_x10 > prev.water_end_x10
                        and row.elec_start_x10 > prev.elec_end_x10
                    )
                    if prev_vacant or seamless:
                        row.seamless_turnover = seamless
                        reading_categories["new_tenant_or_turnover"] += int(w_diff_manual) + int(e_diff_manual)
                        if seamless:
                            warnings.append(
                                f"{sh.sheet_name} {row.room_number}房：上月有租金但本月水电起算底数同时跳升"
                                f"（水 {prev.water_end_x10/10:g}->{row.water_start_x10/10:g}，电 {prev.elec_end_x10/10:g}->{row.elec_start_x10/10:g}），"
                                "已识别为月中无缝换客并自动切分租约"
                            )
                    else:
                        if w_diff_manual and row.water_start_x10 is not None:
                            is_zero_reset = row.water_start_x10 == 0 or (
                                prev.water_end_x10 is not None and prev.water_end_x10 >= 500 and row.water_start_x10 <= 100
                            )
                            row.water_meter_reset = True
                            if is_zero_reset:
                                reading_categories["meter_reset_zero"] += 1
                            else:
                                reading_categories["manual_baseline_edit"] += 1
                                warnings.append(
                                    f"{sh.sheet_name} {row.room_number}房：水表起算底数人工修改"
                                    f"（上月 {prev.water_end_x10/10 if prev.water_end_x10 is not None else '--'} -> 本月起算 {row.water_start_x10/10:g}）"
                                )
                        if e_diff_manual and row.elec_start_x10 is not None:
                            is_zero_reset = row.elec_start_x10 == 0 or (
                                prev.elec_end_x10 is not None and prev.elec_end_x10 >= 500 and row.elec_start_x10 <= 100
                            )
                            row.elec_meter_reset = True
                            if is_zero_reset:
                                reading_categories["meter_reset_zero"] += 1
                            else:
                                reading_categories["manual_baseline_edit"] += 1
                                warnings.append(
                                    f"{sh.sheet_name} {row.room_number}房：电表起算底数人工修改"
                                    f"（上月 {prev.elec_end_x10/10 if prev.elec_end_x10 is not None else '--'} -> 本月起算 {row.elec_start_x10/10:g}）"
                                )

            # Standard formula calculation for this row
            if row.water_end_x10 is not None and row.water_start_x10 is not None:
                w_fee = calc_utility_fee_cents(row.water_end_x10 - row.water_start_x10, row.water_rate_cents)
            else:
                w_fee = 0
            if row.elec_end_x10 is not None and row.elec_start_x10 is not None:
                e_fee = calc_utility_fee_cents(row.elec_end_x10 - row.elec_start_x10, row.elec_rate_cents)
            else:
                e_fee = 0
            other_total = sum(row.fee_items.values())
            std_total = row.rent_cents + other_total + w_fee + e_fee

            # Reconcile broken/hardcoded cells on recorded sheets so SUM matches Excel N229/N89 100%
            if not sh.is_preload_sheet and sh.nonzero_readings_count >= 2 and row.cached_total_cents is not None:
                diff = row.cached_total_cents - std_total
                if diff != 0:
                    row.adjustment_cents = diff
                    row.note = f"原表异常/手改格差额对账 ({diff / 100:+.2f}元)"
                    warnings.append(
                        f"{sh.sheet_name} {row.room_number}房：原表缓存总计 {row.cached_total_cents/100:.2f} "
                        f"与标准公式 {std_total/100:.2f} 差额 {diff/100:+.2f} 元，已自动写入调整项 100% 对齐原表"
                    )

            row_final_total = std_total + row.adjustment_cents
            if not sh.is_preload_sheet:
                sheet_total += row_final_total
            else:
                sheet_total += row.rent_cents + other_total

        sh.exact_total_cents = sheet_total
        prev_sheet_rows = {row.room_number: row for row in sh.rows}

    return ParsedWorkbook(
        building_name=building_name,
        fee_names=fee_names,
        room_numbers=all_rooms_ordered,
        ignored_sheets=ignored_sheets,
        sheets=parsed_sheets,
        warnings=warnings,
        reading_categories=reading_categories,
    )


def build_migration_preview(db: Session, content: bytes, filename: str) -> dict[str, Any]:
    parsed = parse_native_excel_bytes(content, filename)

    existing_building = db.scalar(select(Building).where(Building.name == parsed.building_name))
    existing_yms: set[tuple[int, int]] = set()
    if existing_building is not None:
        rows = db.execute(
            select(Bill.year, Bill.month)
            .where(Bill.building_id == existing_building.id, Bill.bill_type == "monthly")
            .distinct()
        ).all()
        existing_yms = {(int(r[0]), int(r[1])) for r in rows}

    sheets_out = []
    for sh in parsed.sheets:
        sheets_out.append(
            {
                "sheet_name": sh.sheet_name,
                "year": sh.year,
                "month": sh.month,
                "water_rate_cents": sh.water_rate_cents,
                "elec_rate_cents": sh.elec_rate_cents,
                "occupied_count": sh.occupied_count,
                "readings_filled_count": sh.readings_filled_count,
                "nonzero_readings_count": sh.nonzero_readings_count,
                "exact_total_cents": sh.exact_total_cents,
                "expected_excel_sum_cents": sh.expected_excel_sum_cents,
                "is_preload_sheet": sh.is_preload_sheet,
                "default_selected": sh.default_selected,
                "already_exists": (sh.year, sh.month) in existing_yms,
                "note": sh.note,
            }
        )

    return {
        "building_name": parsed.building_name,
        "building_exists": existing_building is not None,
        "fee_names": parsed.fee_names,
        "room_count": len(parsed.room_numbers),
        "ignored_sheets": parsed.ignored_sheets,
        "sheets": sheets_out,
        "warnings": parsed.warnings,
        "reading_categories": parsed.reading_categories,
    }


def commit_migration(
    db: Session,
    *,
    content: bytes,
    filename: str,
    selected_sheets: list[str],
    conflict_mode: str,
    user: User,
    ip_address: str | None = None,
    building_name_override: str | None = None,
) -> dict[str, Any]:
    parsed = parse_native_excel_bytes(content, filename)
    selected_set = set(selected_sheets)
    target_sheets = [sh for sh in parsed.sheets if sh.sheet_name in selected_set]
    if not target_sheets:
        raise ValueError("请至少勾选一个要导入的工作表")

    target_building_name = (
        " ".join(building_name_override.strip().split())
        if building_name_override and building_name_override.strip()
        else parsed.building_name
    )

    # Latest selected sheet determines building current default rates
    latest_sh = target_sheets[-1]
    building = db.scalar(select(Building).where(Building.name == target_building_name))
    if building is None:
        max_order = int(db.scalar(select(func.coalesce(func.max(Building.sort_order), 0))) or 0)
        building = Building(
            name=target_building_name,
            default_water_rate_cents=latest_sh.water_rate_cents,
            default_electricity_rate_cents=latest_sh.elec_rate_cents,
            enabled_fee_names_json=json.dumps(parsed.fee_names, ensure_ascii=False),
            display_round_to_yuan=True,
            sort_order=max_order + 1,
        )
        db.add(building)
        db.flush()
    else:
        building.default_water_rate_cents = latest_sh.water_rate_cents
        building.default_electricity_rate_cents = latest_sh.elec_rate_cents
        existing_fees = json.loads(building.enabled_fee_names_json or "[]")
        merged_fees = list(existing_fees)
        for fn in parsed.fee_names:
            if fn not in merged_fees:
                merged_fees.append(fn)
        building.enabled_fee_names_json = json.dumps(merged_fees, ensure_ascii=False)
        db.add(building)

    # Upsert all rooms preserving Excel order
    existing_rooms = {
        r.room_number: r
        for r in db.scalars(select(Room).where(Room.building_id == building.id)).all()
    }
    for idx, rn in enumerate(parsed.room_numbers, start=1):
        if rn not in existing_rooms:
            rm = Room(
                building_id=building.id,
                room_number=rn,
                floor=infer_floor_from_room_number(rn),
                sort_order=idx,
                status="vacant",
            )
            db.add(rm)
            db.flush()
            existing_rooms[rn] = rm

    # Active lease tracker per room_id during chronological import
    active_leases: dict[int, Lease] = {
        le.room_id: le
        for le in db.scalars(
            select(Lease).where(
                Lease.room_id.in_([r.id for r in existing_rooms.values()]),
                Lease.is_active.is_(True),
            )
        ).all()
    }

    imported_months = 0
    skipped_months = 0
    imported_bills = 0

    for sh in target_sheets:
        # Check existing monthly bills for this (building, year, month)
        existing_month_bills = db.scalars(
            select(Bill).where(
                Bill.building_id == building.id,
                Bill.year == sh.year,
                Bill.month == sh.month,
                Bill.bill_type == "monthly",
            )
        ).all()

        if existing_month_bills:
            if conflict_mode == "skip":
                skipped_months += 1
                continue
            elif conflict_mode == "overwrite":
                db.execute(
                    delete(Bill).where(
                        Bill.building_id == building.id,
                        Bill.year == sh.year,
                        Bill.month == sh.month,
                        Bill.bill_type == "monthly",
                    )
                )
                db.flush()

        imported_months += 1
        prev_y, prev_m = _prev_month(sh.year, sh.month)
        approx_start = date(prev_y, prev_m, 1)

        for row in sh.rows:
            room = existing_rooms[row.room_number]
            cur_lease = active_leases.get(room.id)

            if sh.is_preload_sheet:
                # New-year preload sheet (e.g. 2027.1): initialize occupancy, rent/fees, and prior Dec readings
                if row.water_start_x10 is not None:
                    room.last_water_reading_x10 = row.water_start_x10
                if row.elec_start_x10 is not None:
                    room.last_electricity_reading_x10 = row.elec_start_x10

                if row.is_occupied:
                    if cur_lease is None:
                        cur_lease = Lease(
                            room_id=room.id,
                            rent_cents=row.rent_cents,
                            fixed_fees_json=serialize_fee_items(row.fee_items),
                            initial_water_reading_x10=row.water_start_x10 or 0,
                            initial_elec_reading_x10=row.elec_start_x10 or 0,
                            start_date=approx_start,
                            is_active=True,
                            version=1,
                        )
                        db.add(cur_lease)
                        db.flush()
                        active_leases[room.id] = cur_lease
                    else:
                        cur_lease.rent_cents = row.rent_cents
                        cur_lease.fixed_fees_json = serialize_fee_items(row.fee_items)
                        if row.water_start_x10 is not None:
                            cur_lease.initial_water_reading_x10 = row.water_start_x10
                        if row.elec_start_x10 is not None:
                            cur_lease.initial_elec_reading_x10 = row.elec_start_x10
                        db.add(cur_lease)
                    room.status = "occupied"
                else:
                    if cur_lease is not None:
                        cur_lease.is_active = False
                        cur_lease.end_date = approx_start
                        db.add(cur_lease)
                        active_leases.pop(room.id, None)
                    room.status = "vacant"
                db.add(room)
                continue

            # Standard recorded month sheet
            if row.is_occupied:
                if row.seamless_turnover and cur_lease is not None:
                    # Close previous tenant's anonymous lease and open a fresh one
                    cur_lease.is_active = False
                    cur_lease.end_date = approx_start
                    db.add(cur_lease)
                    db.flush()
                    cur_lease = None

                if cur_lease is None:
                    cur_lease = Lease(
                        room_id=room.id,
                        rent_cents=row.rent_cents,
                        fixed_fees_json=serialize_fee_items(row.fee_items),
                        initial_water_reading_x10=row.water_start_x10 or 0,
                        initial_elec_reading_x10=row.elec_start_x10 or 0,
                        start_date=approx_start,
                        is_active=True,
                        version=1,
                    )
                    db.add(cur_lease)
                    db.flush()
                    active_leases[room.id] = cur_lease
                else:
                    cur_lease.rent_cents = row.rent_cents
                    cur_lease.fixed_fees_json = serialize_fee_items(row.fee_items)
                    db.add(cur_lease)
                room.status = "occupied"
            else:
                if cur_lease is not None:
                    cur_lease.is_active = False
                    cur_lease.end_date = approx_start
                    db.add(cur_lease)
                    db.flush()
                    active_leases.pop(room.id, None)
                    cur_lease = None
                room.status = "vacant"

            # Update room latest meter readings when present
            if row.water_end_x10 is not None:
                room.last_water_reading_x10 = row.water_end_x10
            elif row.water_start_x10 is not None and room.last_water_reading_x10 is None:
                room.last_water_reading_x10 = row.water_start_x10

            if row.elec_end_x10 is not None:
                room.last_electricity_reading_x10 = row.elec_end_x10
            elif row.elec_start_x10 is not None and room.last_electricity_reading_x10 is None:
                room.last_electricity_reading_x10 = row.elec_start_x10
            db.add(room)

            if not row.has_activity:
                continue

            bill_type = "monthly" if (row.is_occupied or row.adjustment_cents != 0 or (row.cached_total_cents or 0) > 0) else "vacant_record"
            bill = Bill(
                building_id=building.id,
                room_id=room.id,
                lease_id=cur_lease.id if cur_lease is not None else None,
                year=sh.year,
                month=sh.month,
                bill_type=bill_type,
                water_start_x10=row.water_start_x10,
                water_end_x10=row.water_end_x10,
                water_rate_cents=row.water_rate_cents,
                water_meter_reset=row.water_meter_reset,
                elec_start_x10=row.elec_start_x10,
                elec_end_x10=row.elec_end_x10,
                elec_rate_cents=row.elec_rate_cents,
                elec_meter_reset=row.elec_meter_reset,
                rent_cents=row.rent_cents,
                fee_items_json=serialize_fee_items(row.fee_items),
                adjustment_cents=row.adjustment_cents,
                is_paid=True if bill_type == "monthly" else False,
                version=1,
                notes=row.note,
            )
            recalculate_bill_fields(bill)
            db.add(bill)
            imported_bills += 1

    record_audit(
        db,
        user=user,
        action="excel_import",
        entity_type="building",
        entity_id=building.id,
        building_id=building.id,
        summary=(
            f"原生 Excel 迁移「{filename}」至楼栋「{building.name}」："
            f"导入 {imported_months} 个月，写入 {imported_bills} 条记录"
            + (f"，跳过 {skipped_months} 个已有月份" if skipped_months else "")
        ),
        changes={
            "filename": filename,
            "selected_sheets": selected_sheets,
            "conflict_mode": conflict_mode,
            "imported_months": imported_months,
            "skipped_months": skipped_months,
            "imported_bills": imported_bills,
        },
        ip_address=ip_address,
    )
    db.commit()

    return {
        "building_id": building.id,
        "building_name": building.name,
        "imported_months": imported_months,
        "skipped_months": skipped_months,
        "imported_bills": imported_bills,
    }
