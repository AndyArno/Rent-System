from __future__ import annotations

import io
from decimal import Decimal
from typing import Literal

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.property import Bill, Building, Room
from app.schemas.billing import BillRowOut
from app.services.billing_engine import (
    effective_elec_rate_cents,
    effective_water_rate_cents,
    parse_json_list,
)
from app.services.billing_service import get_monthly_sheet

MONTH_CN = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]

THIN_SIDE = Side(style="thin", color="000000")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
HEADER_FILL = PatternFill(start_color="E2E4E8", end_color="E2E4E8", fill_type="solid")
HEADER_FONT = Font(name="宋体", size=11, bold=False)
DATA_FONT = Font(name="宋体", size=16, bold=False)
TOTAL_FONT = Font(name="宋体", size=16, bold=True)
HEADER_ALIGN = Alignment(horizontal="left", vertical="center")
DATA_ALIGN = Alignment(horizontal="right", vertical="bottom")
NEG_RED_INT_FMT = r"0;[Red]\-0"
NEG_RED_DEC_FMT = r"0.00;[Red]\-0.00"


def _x10_to_excel_num(val_x10: int | None) -> int | float | None:
    if val_x10 is None:
        return None
    if val_x10 % 10 == 0:
        return int(val_x10 // 10)
    return float(Decimal(val_x10) / Decimal(10))


def _cents_to_excel_num(cents: int | None) -> int | float | None:
    if cents is None:
        return None
    if cents % 100 == 0:
        return int(cents // 100)
    return float(Decimal(cents) / Decimal(100))


def _rate_str(rate_cents: int) -> str:
    d = (Decimal(rate_cents) / Decimal(100)).normalize()
    s = format(d, "f")
    return s


def _adj_suffix(adj_cents: int) -> str:
    if adj_cents == 0:
        return ""
    val = Decimal(adj_cents) / Decimal(100)
    s = format(val.normalize(), "f")
    if s.startswith("-"):
        return s
    return f"+{s}"


def _safe_excel_str(val: str) -> str:
    """Prevent Excel formula injection (DDE/CSV injection) on user-supplied text cells."""
    s = str(val or "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _build_headers(month: int, fee_names: list[str]) -> list[str]:
    m_cn = MONTH_CN[month] if 1 <= month <= 12 else str(month)
    prev_m = 12 if month == 1 else month - 1
    prev_label = "上年十二月" if month == 1 else f"{MONTH_CN[prev_m]}月"
    return [
        "房间号",
        f"{m_cn}月租金",
        *[_safe_excel_str(fn) for fn in fee_names],
        f"{m_cn}月初水",
        f"{prev_label}水",
        "水总计",
        "水费",
        f"{m_cn}月初电",
        f"{prev_label}电",
        "电总计",
        "电费",
        "房租总计",
    ]


def _style_row(ws, row_idx: int, col_count: int, *, is_header: bool = False, money_cols: set[int] | None = None, num_fmt: str = NEG_RED_INT_FMT) -> None:
    ws.row_dimensions[row_idx].height = 24 if is_header else 36
    for c in range(1, col_count + 1):
        cell = ws.cell(row_idx, c)
        cell.border = CELL_BORDER
        cell.alignment = HEADER_ALIGN if is_header else DATA_ALIGN
        cell.font = HEADER_FONT if is_header else DATA_FONT
        if is_header:
            cell.fill = HEADER_FILL
        elif money_cols and c in money_cols:
            cell.number_format = num_fmt


def _auto_fit_columns(ws, col_count: int) -> None:
    for c in range(1, col_count + 1):
        col_letter = get_column_letter(c)
        ws.column_dimensions[col_letter].width = 13 if c > 1 else 11
    # Configure A4 portrait fit-to-1-page-wide to match traditional Excel printing
    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0


def _write_data_row_values_and_formulas(
    ws,
    row_idx: int,
    row: BillRowOut | None,
    *,
    room_number: str,
    fee_names: list[str],
    water_rate_cents: int,
    elec_rate_cents: int,
    money_fmt: str,
    prev_sheet_name: str | None = None,
    use_prev_water_ref: bool = False,
    use_prev_elec_ref: bool = False,
) -> tuple[int, int]:
    """Write one bill row with live formulas and return (total_col_idx, col_count)."""
    n_fees = len(fee_names)
    col_rent = 2
    col_fee_start = 3
    col_w_end = col_fee_start + n_fees
    col_w_start = col_w_end + 1
    col_w_use = col_w_end + 2
    col_w_fee = col_w_end + 3
    col_e_end = col_w_end + 4
    col_e_start = col_w_end + 5
    col_e_use = col_w_end + 6
    col_e_fee = col_w_end + 7
    col_total = col_w_end + 8

    # Room number (sanitize non-numeric strings against Excel formula injection)
    ws.cell(row_idx, 1, int(room_number) if room_number.isdigit() else _safe_excel_str(room_number))

    if row is not None:
        ws.cell(row_idx, col_rent, _cents_to_excel_num(row.rent_cents) if row.rent_cents else None)
        for idx, fn in enumerate(fee_names):
            fc = row.fee_items.get(fn, 0)
            ws.cell(row_idx, col_fee_start + idx, _cents_to_excel_num(fc) if fc else None)
        ws.cell(row_idx, col_w_end, _x10_to_excel_num(row.water_end_x10))
        if use_prev_water_ref and prev_sheet_name:
            ws.cell(row_idx, col_w_start, f"='{prev_sheet_name}'!{get_column_letter(col_w_end)}{row_idx}")
        else:
            ws.cell(row_idx, col_w_start, _x10_to_excel_num(row.water_start_x10))
        ws.cell(row_idx, col_e_end, _x10_to_excel_num(row.elec_end_x10))
        if use_prev_elec_ref and prev_sheet_name:
            ws.cell(row_idx, col_e_start, f"='{prev_sheet_name}'!{get_column_letter(col_e_end)}{row_idx}")
        else:
            ws.cell(row_idx, col_e_start, _x10_to_excel_num(row.elec_start_x10))
        adj_cents = row.adjustment_cents
        w_rate = row.water_rate_cents
        e_rate = row.elec_rate_cents
    else:
        if use_prev_water_ref and prev_sheet_name:
            ws.cell(row_idx, col_w_start, f"='{prev_sheet_name}'!{get_column_letter(col_w_end)}{row_idx}")
        if use_prev_elec_ref and prev_sheet_name:
            ws.cell(row_idx, col_e_start, f"='{prev_sheet_name}'!{get_column_letter(col_e_end)}{row_idx}")
        adj_cents = 0
        w_rate = water_rate_cents
        e_rate = elec_rate_cents

    w_end_l = get_column_letter(col_w_end)
    w_start_l = get_column_letter(col_w_start)
    w_use_l = get_column_letter(col_w_use)
    w_fee_l = get_column_letter(col_w_fee)
    e_end_l = get_column_letter(col_e_end)
    e_start_l = get_column_letter(col_e_start)
    e_use_l = get_column_letter(col_e_use)
    e_fee_l = get_column_letter(col_e_fee)

    # Guard water/elec usage formulas when end reading is blank so Excel does not produce fake negative totals
    if row is not None and row.water_end_x10 is None:
        ws.cell(row_idx, col_w_use, f'=IF({w_end_l}{row_idx}="",0,{w_end_l}{row_idx}-{w_start_l}{row_idx})')
    else:
        ws.cell(row_idx, col_w_use, f"={w_end_l}{row_idx}-{w_start_l}{row_idx}")
    ws.cell(row_idx, col_w_fee, f"={w_use_l}{row_idx}*{_rate_str(w_rate)}")

    if row is not None and row.elec_end_x10 is None:
        ws.cell(row_idx, col_e_use, f'=IF({e_end_l}{row_idx}="",0,{e_end_l}{row_idx}-{e_start_l}{row_idx})')
    else:
        ws.cell(row_idx, col_e_use, f"={e_end_l}{row_idx}-{e_start_l}{row_idx}")
    ws.cell(row_idx, col_e_fee, f"={e_use_l}{row_idx}*{_rate_str(e_rate)}")

    sum_terms = [f"{get_column_letter(col_rent)}{row_idx}"]
    for idx in range(n_fees):
        sum_terms.append(f"{get_column_letter(col_fee_start + idx)}{row_idx}")
    sum_terms.append(f"{w_fee_l}{row_idx}")
    sum_terms.append(f"{e_fee_l}{row_idx}")
    total_formula = "=" + "+".join(sum_terms) + _adj_suffix(adj_cents)
    ws.cell(row_idx, col_total, total_formula)

    money_cols = {col_rent, col_w_fee, col_e_fee, col_total, *range(col_fee_start, col_fee_start + n_fees)}
    _style_row(ws, row_idx, col_total, is_header=False, money_cols=money_cols, num_fmt=money_fmt)
    ws.cell(row_idx, col_total).font = TOTAL_FONT
    return col_total, col_total


def _append_checkout_section(
    ws,
    start_row: int,
    checkout_rows: list[BillRowOut],
    fee_names: list[str],
    money_fmt: str,
) -> int:
    if not checkout_rows:
        return start_row
    r = start_row + 1
    ws.cell(r, 1, "本月退租结算记录").font = TOTAL_FONT
    r += 1
    headers = ["房间号", "退租结算租金", *fee_names, "退租水", "起算水", "水总计", "水费", "退租电", "起算电", "电总计", "电费", "实结总计"]
    for c, h in enumerate(headers, start=1):
        ws.cell(r, c, h)
    _style_row(ws, r, len(headers), is_header=True)
    r += 1
    for co in checkout_rows:
        _write_data_row_values_and_formulas(
            ws,
            r,
            co,
            room_number=co.room_number,
            fee_names=fee_names,
            water_rate_cents=co.water_rate_cents,
            elec_rate_cents=co.elec_rate_cents,
            money_fmt=money_fmt,
        )
        r += 1
    return r


def generate_excel_export(
    db: Session,
    *,
    building_id: int,
    year: int,
    month: int | None,
    mode: Literal["monthly_summary", "monthly_slips", "yearly_workbook"],
    include_vacant: bool = False,
) -> tuple[bytes, str]:
    building = db.get(Building, building_id)
    if building is None:
        raise ValueError("楼栋不存在")

    fee_names = parse_json_list(building.enabled_fee_names_json)
    money_fmt = NEG_RED_INT_FMT if building.display_round_to_yuan else NEG_RED_DEC_FMT

    wb = openpyxl.Workbook()
    # Remove default sheet later
    wb.remove(wb.active)

    if mode in ("monthly_summary", "monthly_slips"):
        target_month = month or 1
        sheet_data = get_monthly_sheet(db, building_id, year, target_month, include_vacant=include_vacant)
        rows = [
            r for r in sheet_data.rows
            if include_vacant or r.bill_type == "monthly"
        ]
        ws = wb.create_sheet(title=f"{year}.{target_month}")
        headers = _build_headers(target_month, fee_names)
        col_count = len(headers)
        total_col_letter = get_column_letter(col_count)

        if mode == "monthly_summary":
            for c, h in enumerate(headers, start=1):
                ws.cell(1, c, h)
            _style_row(ws, 1, col_count, is_header=True)
            row_idx = 2
            for row in rows:
                _write_data_row_values_and_formulas(
                    ws,
                    row_idx,
                    row,
                    room_number=row.room_number,
                    fee_names=fee_names,
                    water_rate_cents=row.water_rate_cents,
                    elec_rate_cents=row.elec_rate_cents,
                    money_fmt=money_fmt,
                )
                row_idx += 1
            sum_row = row_idx
            ws.cell(sum_row, 1, "总计").font = TOTAL_FONT
            ws.cell(sum_row, col_count, f"=SUM({total_col_letter}2:{total_col_letter}{max(2, sum_row - 1)})")
            ws.cell(sum_row, col_count).font = TOTAL_FONT
            ws.cell(sum_row, col_count).number_format = money_fmt
            _append_checkout_section(ws, sum_row, sheet_data.checkout_rows, fee_names, money_fmt)
        else:
            # monthly_slips: repeated header row before every single room (default ignores vacant)
            row_idx = 1
            for row in rows:
                for c, h in enumerate(headers, start=1):
                    ws.cell(row_idx, c, h)
                _style_row(ws, row_idx, col_count, is_header=True)
                row_idx += 1
                _write_data_row_values_and_formulas(
                    ws,
                    row_idx,
                    row,
                    room_number=row.room_number,
                    fee_names=fee_names,
                    water_rate_cents=row.water_rate_cents,
                    elec_rate_cents=row.elec_rate_cents,
                    money_fmt=money_fmt,
                )
                row_idx += 1
            sum_row = row_idx
            ws.cell(sum_row, 1, "总计").font = TOTAL_FONT
            if sum_row > 1:
                ws.cell(sum_row, col_count, f"=SUM({total_col_letter}1:{total_col_letter}{sum_row - 1})")
            else:
                ws.cell(sum_row, col_count, 0)
            ws.cell(sum_row, col_count).font = TOTAL_FONT
            ws.cell(sum_row, col_count).number_format = money_fmt
            _append_checkout_section(ws, sum_row, sheet_data.checkout_rows, fee_names, money_fmt)

        _auto_fit_columns(ws, col_count)
        filename = f"{building.name}_{year}.{target_month}_{'打印版' if mode == 'monthly_slips' else '汇总'}.xlsx"
    else:
        # yearly_workbook: 12 sheets YYYY.1..YYYY.12 with fixed unarchived room row numbers & live cross-sheet formulas
        all_rooms = db.scalars(
            select(Room)
            .where(Room.building_id == building_id, Room.is_archived.is_(False))
            .order_by(Room.sort_order.asc(), Room.id.asc())
        ).all()

        prev_month_rows_by_room: dict[int, BillRowOut] = {}
        for m in range(1, 13):
            sname = f"{year}.{m}"
            prev_sname = f"{year}.{m - 1}" if m > 1 else None
            ws = wb.create_sheet(title=sname)
            headers = _build_headers(m, fee_names)
            col_count = len(headers)
            total_col_letter = get_column_letter(col_count)

            sheet_data = get_monthly_sheet(db, building_id, year, m, include_vacant=True)
            row_by_room = {r.room_id: r for r in sheet_data.rows}

            row_idx = 1
            for room in all_rooms:
                for c, h in enumerate(headers, start=1):
                    ws.cell(row_idx, c, h)
                _style_row(ws, row_idx, col_count, is_header=True)
                row_idx += 1

                cur_row = row_by_room.get(room.id)
                prev_row = prev_month_rows_by_room.get(room.id)

                use_prev_w = False
                use_prev_e = False
                if m > 1 and prev_sname is not None:
                    if cur_row is None:
                        use_prev_w = True
                        use_prev_e = True
                    else:
                        if not cur_row.water_meter_reset and (
                            cur_row.water_start_x10 is None
                            or (prev_row is not None and prev_row.water_end_x10 == cur_row.water_start_x10)
                        ):
                            use_prev_w = True
                        if not cur_row.elec_meter_reset and (
                            cur_row.elec_start_x10 is None
                            or (prev_row is not None and prev_row.elec_end_x10 == cur_row.elec_start_x10)
                        ):
                            use_prev_e = True

                _write_data_row_values_and_formulas(
                    ws,
                    row_idx,
                    cur_row,
                    room_number=room.room_number,
                    fee_names=fee_names,
                    water_rate_cents=effective_water_rate_cents(building, room),
                    elec_rate_cents=effective_elec_rate_cents(building, room),
                    money_fmt=money_fmt,
                    prev_sheet_name=prev_sname,
                    use_prev_water_ref=use_prev_w,
                    use_prev_elec_ref=use_prev_e,
                )
                row_idx += 1

            sum_row = row_idx
            ws.cell(sum_row, 1, "总计").font = TOTAL_FONT
            if sum_row > 1:
                ws.cell(sum_row, col_count, f"=SUM({total_col_letter}1:{total_col_letter}{sum_row - 1})")
            else:
                ws.cell(sum_row, col_count, 0)
            ws.cell(sum_row, col_count).font = TOTAL_FONT
            ws.cell(sum_row, col_count).number_format = money_fmt

            _append_checkout_section(ws, sum_row, sheet_data.checkout_rows, fee_names, money_fmt)
            _auto_fit_columns(ws, col_count)
            prev_month_rows_by_room = row_by_room

        filename = f"{building.name}_{year}_年度账本.xlsx"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), filename
