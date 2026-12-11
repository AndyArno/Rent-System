from __future__ import annotations

import base64
import io
import json
import re
from typing import Any

import httpx
from fastapi import HTTPException, status
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.property import Building
from app.services.settings_service import DEFAULT_VISION_PROMPT_TEMPLATE, get_setting_map
from app.core.formatting import format_reading_x10, parse_reading_to_x10
from app.core.security import decrypt_secret, validate_external_http_url
from app.services.billing_service import get_monthly_sheet

MAX_IMAGE_EDGE = 1800
MAX_RAW_IMAGE_BYTES = 8 * 1024 * 1024
# Guard against image decompression bombs on low-RAM VPS
Image.MAX_IMAGE_PIXELS = 25_000_000


def normalize_image_to_jpeg_base64(raw_bytes: bytes) -> str:
    """Apply EXIF orientation correction and normalize image safely to JPEG base64."""
    if not raw_bytes or len(raw_bytes) > MAX_RAW_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_IMAGE", "detail": "图片为空或超过单张 8 MB 限制"},
        )
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            elif img.mode == "L":
                img = img.convert("RGB")
            w, h = img.size
            if max(w, h) > MAX_IMAGE_EDGE:
                img.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=82, optimize=True)
            return base64.b64encode(out.getvalue()).decode("ascii")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "IMAGE_DECODE_FAILED", "detail": f"无法解析上传的图片：{exc}"},
        ) from exc


def build_vision_prompt(
    building_name: str,
    year: int,
    month: int,
    ref_rows: list[dict[str, Any]],
    custom_template: str | None = None,
) -> str:
    ref_lines = [
        f"- 房号 {r['room_number']}: 上月水={r['water_start']}, 上月电={r['elec_start']}"
        for r in ref_rows
    ]
    room_refs_text = "\n".join(ref_lines) if ref_lines else "（自动匹配楼栋模式：请准确识别照片上所有手写房号与水电读数）"
    template = (custom_template or "").strip() or DEFAULT_VISION_PROMPT_TEMPLATE
    return (
        template.replace("{building_name}", str(building_name))
        .replace("{year}", str(year))
        .replace("{month}", str(month))
        .replace("{room_refs}", room_refs_text)
    )


def extract_vision_payload_from_llm_text(text: str) -> tuple[str | None, list[dict[str, Any]]]:
    """Parse LLM output into (notebook_date, items). Supports both JSON object and legacy JSON array."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()

    parsed: Any = None
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        obj_match = re.search(r"\{[\s\S]*\}", cleaned)
        arr_match = re.search(r"\[[\s\S]*\]", cleaned)
        candidates = []
        if obj_match:
            candidates.append(obj_match.group(0))
        if arr_match:
            candidates.append(arr_match.group(0))
        for cand in candidates:
            try:
                parsed = json.loads(cand)
                break
            except json.JSONDecodeError:
                continue
        if parsed is None:
            raise ValueError("视觉模型未返回可解析的 JSON 数据")

    notebook_date: str | None = None
    items: Any = parsed

    if isinstance(parsed, dict):
        raw_dt = parsed.get("notebook_date") or parsed.get("date") or parsed.get("record_date")
        if raw_dt is not None:
            dt_str = str(raw_dt).strip()
            if dt_str and dt_str.lower() not in ("null", "none", "n/a", "无"):
                notebook_date = dt_str
        for key in ("items", "readings", "data", "rows"):
            if isinstance(parsed.get(key), list):
                items = parsed[key]
                break

    if not isinstance(items, list):
        raise ValueError("视觉模型返回的 JSON 中缺少有效的读数列表")

    return notebook_date, [item for item in items if isinstance(item, dict)]


def extract_json_array_from_llm_text(text: str) -> list[dict[str, Any]]:
    _, items = extract_vision_payload_from_llm_text(text)
    return items


def _roll_month_forward(y: int | None, mo: int) -> tuple[int | None, int]:
    if mo == 12:
        return (y + 1 if y is not None else None), 1
    return y, mo + 1


def parse_notebook_date(raw_date: str | None) -> tuple[str | None, int | None, int | None, int | None]:
    """Parse handwritten date / billing month and normalize to billing YYYY-MM (or MM).

    Rule: readings taken at month-end (day >= 20, e.g. 2026-11-29 or 2026-10-31) belong to the
    following billing month (2026-12 / 2026-11); readings taken early in a month (day < 20,
    e.g. 2026-11-01) belong to that same billing month (2026-11).
    """
    if not raw_date:
        return None, None, None, None
    s = raw_date.strip()
    if not s:
        return None, None, None, None

    # Full YYYY + M + D -> roll day >= 20 into next month
    m_ymd = re.search(r"(20\d{2})\s*[-./年\s]\s*(\d{1,2})\s*[-./月\s]\s*(\d{1,2})", s)
    if m_ymd:
        y, mo, d = int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            if d >= 20:
                y, mo = _roll_month_forward(y, mo)
            assert y is not None
            return f"{y:04d}-{mo:02d}", y, mo, d

    # Year + Month only (already billing YYYY-MM)
    m_ym = re.search(r"(20\d{2})\s*[-./年\s]\s*(\d{1,2})(?!\d)", s)
    if m_ym:
        y, mo = int(m_ym.group(1)), int(m_ym.group(2))
        if 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}", y, mo, None

    # Month + Day without year -> roll day >= 20 into next month
    m_md = re.search(r"\b(\d{1,2})\s*[-./月]\s*(\d{1,2})\b", s)
    if m_md:
        mo, d = int(m_md.group(1)), int(m_md.group(2))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            if d >= 20:
                _, mo = _roll_month_forward(None, mo)
            return f"{mo:02d}月", None, mo, d

    # Bare month like "12" or "12月"
    m_m = re.fullmatch(r"(\d{1,2})\s*月?", s)
    if m_m:
        mo = int(m_m.group(1))
        if 1 <= mo <= 12:
            return f"{mo:02d}月", None, mo, None

    return s, None, None, None


def evaluate_notebook_date(raw_date: str | None, target_year: int, target_month: int) -> dict[str, Any]:
    norm, det_y, det_m, det_d = parse_notebook_date(raw_date)
    if det_y is None and det_m is None:
        return {
            "notebook_date": norm,
            "detected_year": None,
            "detected_month": None,
            "detected_day": None,
            "date_mismatch": False,
            "date_warning": None,
        }

    year_diff = det_y is not None and det_y != target_year
    month_diff = det_m is not None and det_m != target_month
    mismatch = year_diff or month_diff
    warning: str | None = None

    if mismatch:
        warning = (
            f"照片归属年月为 {norm}，与当前选中的 {target_year} 年 {target_month} 月不一致，请确认是否选错月份！"
        )

    return {
        "notebook_date": norm,
        "detected_year": det_y,
        "detected_month": det_m,
        "detected_day": det_d,
        "date_mismatch": mismatch,
        "date_warning": warning,
    }


async def call_external_vision_llm(
    *,
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    image_b64_list: list[str],
) -> str:
    content_parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for b64 in image_b64_list:
        content_parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            }
        )

    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": content_parts}],
        "temperature": 0.1,
        "max_tokens": 8192,
    }

    try:
        async with httpx.AsyncClient(timeout=75.0, follow_redirects=False) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": "LLM_TIMEOUT", "detail": "外部视觉大模型识别超时，请减少单次照片数量或稍后重试"},
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_HTTP_ERROR", "detail": f"调用外部视觉大模型失败：{exc}"},
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "LLM_API_ERROR",
                "detail": f"外部视觉大模型返回错误 ({resp.status_code})：{resp.text[:200]}",
            },
        )

    data = resp.json()
    try:
        msg_content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_BAD_RESPONSE", "detail": "外部视觉大模型返回结构异常"},
        ) from exc

    if isinstance(msg_content, list):
        return "".join(part.get("text", "") for part in msg_content if isinstance(part, dict))
    return str(msg_content or "")


def _score_building_candidates(
    db: Session,
    *,
    parsed_items: list[dict[str, Any]],
    check_year: int,
    check_month: int,
    current_building_id: int | None = None,
) -> dict[str, Any]:
    """Score every active building by room-number hit rate + baseline reading plausibility."""
    buildings = db.scalars(
        select(Building)
        .where(Building.is_deleted == 0, Building.is_archived == 0)
        .order_by(Building.sort_order.asc(), Building.id.asc())
    ).all()

    total_items = len(parsed_items)
    if not buildings or total_items == 0:
        return {
            "best": None,
            "current": None,
            "building_mismatch": False,
            "building_warning": None,
            "candidates": [],
        }

    candidates: list[dict[str, Any]] = []
    for b in buildings:
        sheet = get_monthly_sheet(db, b.id, check_year, check_month, include_vacant=True)
        row_by_rn = {r.room_number: r for r in sheet.rows}
        matched_rooms = 0
        compared_readings = 0
        plausible_readings = 0.0

        for item in parsed_items:
            rn = str(item.get("room_number", "")).strip()
            row = row_by_rn.get(rn)
            if row is None:
                continue
            matched_rooms += 1

            w_end = parse_reading_to_x10(item.get("water_end"))
            e_end = parse_reading_to_x10(item.get("elec_end"))

            if w_end is not None and row.water_start_x10 is not None and row.water_start_x10 > 0:
                compared_readings += 1
                diff = w_end - row.water_start_x10
                if 0 <= diff <= 300:
                    plausible_readings += 1.0
                elif 0 <= diff <= 800:
                    plausible_readings += 0.5

            if e_end is not None and row.elec_start_x10 is not None and row.elec_start_x10 > 0:
                compared_readings += 1
                diff = e_end - row.elec_start_x10
                if 0 <= diff <= 6000:
                    plausible_readings += 1.0
                elif 0 <= diff <= 15000:
                    plausible_readings += 0.5

        room_hit_ratio = matched_rooms / total_items
        reading_fit_ratio = (plausible_readings / compared_readings) if compared_readings > 0 else 0.5
        size_proximity = matched_rooms / max(len(row_by_rn), total_items, 1)
        score = round(0.45 * room_hit_ratio + 0.45 * reading_fit_ratio + 0.10 * size_proximity, 4)

        candidates.append(
            {
                "building_id": b.id,
                "building_name": b.name,
                "matched_rooms": matched_rooms,
                "total_items": total_items,
                "room_hit_ratio": round(room_hit_ratio, 4),
                "compared_readings": compared_readings,
                "reading_fit_ratio": round(reading_fit_ratio, 4),
                "score": score,
            }
        )

    candidates.sort(key=lambda c: (c["score"], c["matched_rooms"]), reverse=True)
    best = candidates[0]
    current = next((c for c in candidates if c["building_id"] == current_building_id), None)

    building_mismatch = False
    building_warning: str | None = None
    if current is not None and best["building_id"] != current["building_id"] and best["matched_rooms"] >= 1:
        score_gap = best["score"] - current["score"]
        clear_room_gap = current["room_hit_ratio"] < 0.70 and best["room_hit_ratio"] >= 0.85
        if (best["score"] >= 0.60 and score_gap >= 0.12) or clear_room_gap:
            building_mismatch = True
            if best["matched_rooms"] > current["matched_rooms"]:
                building_warning = (
                    f"照片房号更匹配【{best['building_name']}】（命中 {best['matched_rooms']}/{total_items} 间），"
                    f"当前所选【{current['building_name']}】仅命中 {current['matched_rooms']}/{total_items} 间，请确认是否选错楼栋！"
                )
            else:
                building_warning = (
                    f"照片水电读数更符合【{best['building_name']}】的上月底数（吻合度 {int(best['reading_fit_ratio'] * 100)}%），"
                    f"与当前所选【{current['building_name']}】（吻合度 {int(current['reading_fit_ratio'] * 100)}%）差异较大，请确认是否选错楼栋！"
                )

    return {
        "best": best,
        "current": current,
        "building_mismatch": building_mismatch,
        "building_warning": building_warning,
        "candidates": candidates,
    }


def _match_parsed_items_to_sheet(
    db: Session,
    *,
    building_id: int,
    year: int,
    month: int,
    parsed_items: list[dict[str, Any]],
    raw_notebook_date: str | None,
    auto_detected_building: bool = False,
) -> dict[str, Any]:
    sheet = get_monthly_sheet(db, building_id, year, month, include_vacant=True)
    row_by_room_num = {r.room_number: r for r in sheet.rows}
    date_info = evaluate_notebook_date(raw_notebook_date, year, month)

    # Check building match using detected month when available so double-mismatch (wrong building + wrong month) still detects the right building
    check_y = date_info["detected_year"] or year
    check_m = date_info["detected_month"] or month
    b_match = _score_building_candidates(
        db,
        parsed_items=parsed_items,
        check_year=check_y,
        check_month=check_m,
        current_building_id=building_id,
    )

    results: list[dict[str, Any]] = []
    for item in parsed_items:
        rn = str(item.get("room_number", "")).strip()
        w_end_x10 = parse_reading_to_x10(item.get("water_end"))
        e_end_x10 = parse_reading_to_x10(item.get("elec_end"))
        confidence = str(item.get("confidence", "high")).lower()
        note = str(item.get("note", "") or "").strip()

        raw_w_unc = item.get("water_uncertain")
        raw_e_unc = item.get("elec_uncertain")
        water_uncertain = bool(raw_w_unc) if raw_w_unc is not None else False
        elec_uncertain = bool(raw_e_unc) if raw_e_unc is not None else False

        # Fallback: if model marked row confidence != high without per-field booleans, infer from note
        if confidence != "high" and not water_uncertain and not elec_uncertain:
            mentions_water = "水" in note
            mentions_elec = "电" in note
            mentions_room_only = ("房号" in note) and not mentions_water and not mentions_elec
            if mentions_water and not mentions_elec:
                water_uncertain = True
            elif mentions_elec and not mentions_water:
                elec_uncertain = True
            elif not mentions_room_only:
                water_uncertain = w_end_x10 is not None
                elec_uncertain = e_end_x10 is not None

        if water_uncertain or elec_uncertain:
            confidence = "low"

        matched = row_by_room_num.get(rn)
        flags: list[str] = []
        water_warning: str | None = None
        elec_warning: str | None = None

        if water_uncertain:
            water_warning = "字迹存疑"
            flags.append("水表字迹存疑，请对照原图核对")
        if elec_uncertain:
            elec_warning = "字迹存疑"
            flags.append("电表字迹存疑，请对照原图核对")
        if confidence != "high" and not water_uncertain and not elec_uncertain:
            flags.append("字迹存疑，请对照原图核对")

        if matched is None:
            flags.append("未匹配到该楼栋房号")
            results.append(
                {
                    "room_id": None,
                    "room_number": rn,
                    "water_start_x10": None,
                    "water_end_x10": w_end_x10,
                    "elec_start_x10": None,
                    "elec_end_x10": e_end_x10,
                    "water_uncertain": water_uncertain,
                    "elec_uncertain": elec_uncertain,
                    "water_warning": water_warning,
                    "elec_warning": elec_warning,
                    "is_paid_locked": False,
                    "version": None,
                    "confidence": confidence,
                    "note": note,
                    "flags": flags,
                    "has_warning": True,
                    "selected": False,
                }
            )
            continue

        if matched.is_paid:
            flags.append("该房本月已收款锁定，不可直接覆盖")

        if w_end_x10 is not None and matched.water_start_x10 is not None:
            wu = w_end_x10 - matched.water_start_x10
            if wu < 0:
                water_warning = "读数倒挂"
                flags.append("水表读数小于上月（倒挂）")
            elif wu > sheet.water_warn_threshold_x10:
                water_warning = water_warning or "用量偏高"
                flags.append(f"用水量 {wu/10:g} 吨偏高预警")

        if e_end_x10 is not None and matched.elec_start_x10 is not None:
            eu = e_end_x10 - matched.elec_start_x10
            if eu < 0:
                elec_warning = "读数倒挂"
                flags.append("电表读数小于上月（倒挂）")
            elif eu > sheet.elec_warn_threshold_x10:
                elec_warning = elec_warning or "用量偏高"
                flags.append(f"用电量 {eu/10:g} 度偏高预警")

        has_warning = len(flags) > 0
        results.append(
            {
                "room_id": matched.room_id,
                "room_number": matched.room_number,
                "water_start_x10": matched.water_start_x10,
                "water_end_x10": w_end_x10,
                "elec_start_x10": matched.elec_start_x10,
                "elec_end_x10": e_end_x10,
                "water_uncertain": water_uncertain,
                "elec_uncertain": elec_uncertain,
                "water_warning": water_warning,
                "elec_warning": elec_warning,
                "is_paid_locked": matched.is_paid,
                "version": matched.version,
                "confidence": confidence,
                "note": note,
                "flags": flags,
                "has_warning": has_warning,
                "selected": (not matched.is_paid) and (w_end_x10 is not None or e_end_x10 is not None),
            }
        )

    # Sort warning / suspicious items to the top for priority human review
    results.sort(key=lambda x: (0 if x["has_warning"] else 1, x["room_number"]))

    best = b_match["best"]
    cur_match = b_match["current"]
    return {
        "building_id": building_id,
        "building_name": sheet.building_name,
        "auto_detected_building": auto_detected_building,
        "matched_room_count": cur_match["matched_rooms"] if cur_match else 0,
        "building_mismatch": b_match["building_mismatch"],
        "building_warning": b_match["building_warning"],
        "suggested_building_id": best["building_id"] if (b_match["building_mismatch"] and best) else None,
        "suggested_building_name": best["building_name"] if (b_match["building_mismatch"] and best) else None,
        "year": year,
        "month": month,
        "notebook_date": date_info["notebook_date"],
        "detected_year": date_info["detected_year"],
        "detected_month": date_info["detected_month"],
        "detected_day": date_info["detected_day"],
        "date_mismatch": date_info["date_mismatch"],
        "date_warning": date_info["date_warning"],
        "items": results,
        "raw_parsed_items": parsed_items,
        "warning_count": sum(1 for x in results if x["has_warning"]),
        "total_count": len(results),
    }


def rematch_parsed_items(
    db: Session,
    *,
    building_id: int,
    year: int,
    month: int,
    raw_items: list[dict[str, Any]],
    notebook_date: str | None = None,
) -> dict[str, Any]:
    """Re-match already-recognized LLM items against another building or month without calling AI again."""
    return _match_parsed_items_to_sheet(
        db,
        building_id=building_id,
        year=year,
        month=month,
        parsed_items=raw_items,
        raw_notebook_date=notebook_date,
        auto_detected_building=False,
    )


async def parse_handwritten_notebook_images(
    db: Session,
    *,
    building_id: int | None,
    year: int,
    month: int,
    images_bytes: list[bytes],
) -> dict[str, Any]:
    if not images_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_IMAGE_COUNT", "detail": "请至少上传一张手写抄表本照片"},
        )

    kv = get_setting_map(db)
    base_url = kv.get("llm_base_url", "").strip()
    model = kv.get("llm_vision_model", "").strip()
    enc_key = kv.get("llm_api_key_enc", "").strip()
    if not base_url or not model or not enc_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "LLM_NOT_CONFIGURED", "detail": "请先由管理员在「系统设置」中配置外部 OpenAI 兼容视觉 API"},
        )
    base_url = validate_external_http_url(base_url, require_https=get_settings().https_enabled)
    try:
        api_key = decrypt_secret(enc_key)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "LLM_KEY_INVALID", "detail": "外部视觉 API 密钥无法解密，请重新在设置页保存"},
        ) from exc

    is_auto_building = building_id is None or building_id <= 0
    if not is_auto_building:
        assert building_id is not None
        sheet = get_monthly_sheet(db, building_id, year, month, include_vacant=True)
        prompt_building_name = sheet.building_name
        ref_rows = [
            {
                "room_number": r.room_number,
                "water_start": format_reading_x10(r.water_start_x10),
                "elec_start": format_reading_x10(r.elec_start_x10),
            }
            for r in sheet.rows
        ]
    else:
        prompt_building_name = "自动识别楼栋"
        ref_rows = []

    prompt = build_vision_prompt(
        prompt_building_name,
        year,
        month,
        ref_rows,
        custom_template=kv.get("llm_vision_prompt", ""),
    )
    b64_list = [normalize_image_to_jpeg_base64(b) for b in images_bytes]

    raw_text = await call_external_vision_llm(
        base_url=base_url,
        api_key=api_key,
        model=model,
        prompt=prompt,
        image_b64_list=b64_list,
    )

    try:
        raw_notebook_date, parsed_items = extract_vision_payload_from_llm_text(raw_text)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_JSON_PARSE_ERROR", "detail": str(exc)},
        ) from exc

    resolved_building_id = building_id
    auto_detected = False
    if is_auto_building:
        date_info = evaluate_notebook_date(raw_notebook_date, year, month)
        check_y = date_info["detected_year"] or year
        check_m = date_info["detected_month"] or month
        scored = _score_building_candidates(
            db,
            parsed_items=parsed_items,
            check_year=check_y,
            check_month=check_m,
            current_building_id=None,
        )
        best = scored["best"]
        if best is None:
            first_b = db.scalar(
                select(Building)
                .where(Building.is_deleted == 0, Building.is_archived == 0)
                .order_by(Building.sort_order.asc(), Building.id.asc())
            )
            if first_b is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "NO_BUILDING", "detail": "请先在「房源与租户」创建楼栋"},
                )
            resolved_building_id = first_b.id
        else:
            resolved_building_id = best["building_id"]
            auto_detected = True

    assert resolved_building_id is not None
    return _match_parsed_items_to_sheet(
        db,
        building_id=resolved_building_id,
        year=year,
        month=month,
        parsed_items=parsed_items,
        raw_notebook_date=raw_notebook_date,
        auto_detected_building=auto_detected,
    )
