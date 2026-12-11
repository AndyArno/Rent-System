from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


def round_half_up_int(value: Decimal) -> int:
    """Round a Decimal to the nearest integer using standard ROUND_HALF_UP.

    Examples:
        Decimal("2.5") -> 3
        Decimal("-2.5") -> -3
    """
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def round_cents_to_yuan(cents: int) -> int:
    """Convert integer cents to integer yuan using exact ROUND_HALF_UP (Option A)."""
    return round_half_up_int(Decimal(cents) / Decimal(100))


def calc_utility_fee_cents(usage_x10: int, rate_cents: int) -> int:
    """Compute utility fee in integer cents from usage_x10 and rate_cents.

    Formula: ROUND_HALF_UP(usage_x10 * rate_cents / 10).
    """
    return round_half_up_int((Decimal(usage_x10) * Decimal(rate_cents)) / Decimal(10))


def format_money_cents(cents: int, *, round_to_yuan: bool = True) -> str:
    """Format integer cents to display text with red-friendly '-xxx' sign (never parentheses)."""
    if round_to_yuan:
        return str(round_cents_to_yuan(cents))
    sign = "-" if cents < 0 else ""
    abs_cents = abs(cents)
    yuan, rem = divmod(abs_cents, 100)
    return f"{sign}{yuan}.{rem:02d}"


def format_reading_x10(value_x10: int | None) -> str:
    """Format _x10 integer meter reading cleanly: no '.0' for whole readings."""
    if value_x10 is None:
        return "--"
    if value_x10 % 10 == 0:
        return str(value_x10 // 10)
    sign = "-" if value_x10 < 0 else ""
    abs_val = abs(value_x10)
    whole, frac = divmod(abs_val, 10)
    return f"{sign}{whole}.{frac}"


def parse_reading_to_x10(raw: str | int | float | Decimal | None) -> int | None:
    """Parse user/Excel numeric reading into integer _x10 with ROUND_HALF_UP."""
    if raw is None:
        return None
    if isinstance(raw, str):
        s = raw.strip()
        if not s or s == "--":
            return None
        d = Decimal(s)
    elif isinstance(raw, Decimal):
        d = raw
    else:
        d = Decimal(str(raw))
    return round_half_up_int(d * Decimal(10))


def parse_yuan_to_cents(raw: str | int | float | Decimal | None) -> int:
    """Parse yuan amount into integer cents with ROUND_HALF_UP."""
    if raw is None:
        return 0
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return 0
        d = Decimal(s)
    elif isinstance(raw, Decimal):
        d = raw
    else:
        d = Decimal(str(raw))
    return round_half_up_int(d * Decimal(100))
