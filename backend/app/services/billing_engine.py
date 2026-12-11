from __future__ import annotations

import json
import re
from typing import Any
from uuid import uuid4

from app.core.formatting import calc_utility_fee_cents
from app.models.property import Bill, Building, Lease, Room


def parse_json_dict(raw: str | None) -> dict[str, int]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): int(v) for k, v in data.items() if v is not None}
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    return {}


def parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x) for x in data if str(x).strip()]
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    return []


def effective_water_rate_cents(building: Building, room: Room) -> int:
    return int(room.water_rate_cents) if room.water_rate_cents is not None else int(building.default_water_rate_cents)


def effective_elec_rate_cents(building: Building, room: Room) -> int:
    return (
        int(room.electricity_rate_cents)
        if room.electricity_rate_cents is not None
        else int(building.default_electricity_rate_cents)
    )


def recalculate_bill_fields(bill: Bill) -> Bill:
    """Recompute usage, utility fees, other fees total, and exact-cent total on a Bill."""
    if bill.water_end_x10 is not None and bill.water_start_x10 is not None:
        bill.water_usage_x10 = int(bill.water_end_x10) - int(bill.water_start_x10)
        bill.water_fee_cents = calc_utility_fee_cents(bill.water_usage_x10, int(bill.water_rate_cents))
    else:
        bill.water_usage_x10 = 0
        bill.water_fee_cents = 0

    if bill.elec_end_x10 is not None and bill.elec_start_x10 is not None:
        bill.elec_usage_x10 = int(bill.elec_end_x10) - int(bill.elec_start_x10)
        bill.elec_fee_cents = calc_utility_fee_cents(bill.elec_usage_x10, int(bill.elec_rate_cents))
    else:
        bill.elec_usage_x10 = 0
        bill.elec_fee_cents = 0

    fee_items = parse_json_dict(bill.fee_items_json)
    bill.other_fees_total_cents = sum(int(v) for v in fee_items.values())
    bill.rent_cents = int(bill.rent_cents or 0)
    bill.adjustment_cents = int(bill.adjustment_cents or 0)
    bill.total_cents = (
        bill.rent_cents
        + int(bill.other_fees_total_cents)
        + int(bill.water_fee_cents)
        + int(bill.elec_fee_cents)
        + bill.adjustment_cents
    )
    return bill


def mask_id_card(id_card: str | None) -> str | None:
    if not id_card:
        return None
    s = id_card.strip()
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}{'*' * (len(s) - 8)}{s[-4:]}"


def infer_floor_from_room_number(room_number: str) -> int:
    """Infer floor number from room number like '201' -> 2, '1002' -> 10, 'A301' -> 3."""
    m = re.search(r"(\d+)", room_number.strip())
    if not m:
        return 1
    digits = m.group(1)
    if len(digits) >= 3:
        return int(digits[:-2])
    return 1


def sort_key_room_number(room_number: str) -> tuple[int, str]:
    m = re.search(r"(\d+)", room_number.strip())
    if m:
        return (int(m.group(1)), room_number)
    return (999999, room_number)


def serialize_fee_items(fee_items: dict[str, Any] | None) -> str:
    if not fee_items:
        return "{}"
    cleaned = {str(k): int(v) for k, v in fee_items.items() if str(k).strip()}
    return json.dumps(cleaned, ensure_ascii=False)


def parse_lease_tenants(lease: Lease) -> list[dict[str, str]]:
    """Return normalized list of occupants [{uid, name, phone, id_card}] for a Lease."""
    raw = getattr(lease, "tenants_json", None)
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list) and len(parsed) > 0:
                out: list[dict[str, str]] = []
                for idx, item in enumerate(parsed):
                    if not isinstance(item, dict):
                        continue
                    uid = str(item.get("uid") or f"t{idx + 1}").strip()
                    name = str(item.get("name") or "").strip()
                    phone = str(item.get("phone") or "").strip()
                    id_card = str(item.get("id_card") or "").strip()
                    if name or phone or id_card:
                        out.append(
                            {"uid": uid, "name": name, "phone": phone, "id_card": id_card}
                        )
                if out:
                    return out
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

    legacy_name = (lease.tenant_name or "").strip()
    legacy_phone = (lease.tenant_phone or "").strip()
    legacy_id = (lease.tenant_id_card or "").strip()
    if legacy_name or legacy_phone or legacy_id:
        return [
            {
                "uid": "t1",
                "name": legacy_name,
                "phone": legacy_phone,
                "id_card": legacy_id,
            }
        ]
    return []


def normalize_tenants_input(
    incoming: list[dict[str, Any]],
    existing: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Normalize incoming occupants list, preserving unrevealed id_cards when id_card is None."""
    existing_by_uid = {t["uid"]: t for t in (existing or []) if t.get("uid")}
    result: list[dict[str, str]] = []
    seen_uids: set[str] = set()
    for item in incoming:
        uid = str(item.get("uid") or "").strip()
        if not uid or uid in seen_uids:
            uid = uuid4().hex[:8]
        seen_uids.add(uid)
        name = str(item.get("name") or "").strip()
        phone = str(item.get("phone") or "").strip()
        raw_id = item.get("id_card")
        if raw_id is None:
            id_card = existing_by_uid.get(uid, {}).get("id_card", "")
        else:
            id_card = str(raw_id).strip()
        if not (name or phone or id_card):
            continue
        result.append({"uid": uid, "name": name, "phone": phone, "id_card": id_card})
    return result


def apply_tenants_to_lease(lease: Lease, tenants: list[dict[str, str]]) -> None:
    """Persist occupants JSON and synchronize legacy summary columns on Lease."""
    lease.tenants_json = json.dumps(tenants, ensure_ascii=False)
    names = [t["name"] for t in tenants if t.get("name")]
    phones = [t["phone"] for t in tenants if t.get("phone")]
    id_cards = [t["id_card"] for t in tenants if t.get("id_card")]
    lease.tenant_name = ("、".join(names))[:64] if names else None
    lease.tenant_phone = phones[0][:32] if phones else None
    lease.tenant_id_card = id_cards[0][:64] if id_cards else None


def redact_tenants_for_audit(tenants: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Strip plaintext ID cards before recording occupants in audit logs."""
    return [
        {
            "uid": t.get("uid", ""),
            "name": t.get("name", ""),
            "phone": t.get("phone", ""),
            "has_id_card": bool(t.get("id_card")),
        }
        for t in tenants
    ]
