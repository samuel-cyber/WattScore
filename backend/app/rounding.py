"""Rounding at the API boundary: litres 1 dp, naira whole numbers, other numbers 3 dp.

The engine never rounds. Rules are chosen by JSON key so every response (and every
mock) rounds the same way.
"""

from __future__ import annotations

from typing import Any

NAIRA_KEYS = {
    "unit_price", "amount_paid", "bank_amount", "price_per_litre",
    "verified_monthly_spend", "bank_verified", "receipted_cash", "physics_cap_monthly",
    "projected_monthly_saving", "max_affordable_payment", "max_principal",
}
ONE_DP_KEYS = {
    "hours", "hours_start", "hours_end", "implied_load_kw", "load_kw", "daytime_load_kw",
    "temp_c", "temp_anomaly_c", "payback_months", "kwp", "daytime_hours_per_week",
}


def _round_number(key: str | None, x: float) -> int | float:
    k = key or ""
    if "naira" in k or k in NAIRA_KEYS:
        return int(round(x))
    if (
        "litres" in k
        or "co2" in k
        or k.endswith("_pct")
        or k.startswith("payback_months")
        or k in ONE_DP_KEYS
    ):
        return round(x, 1)
    return round(x, 3)


def round_json(value: Any, key: str | None = None) -> Any:
    """Round every float in a JSON-like structure by the rule for its key."""
    if isinstance(value, dict):
        return {k: round_json(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [round_json(v, key) for v in value]
    if isinstance(value, float):
        return _round_number(key, value)
    return value
