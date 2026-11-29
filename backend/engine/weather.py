"""Read cached NASA POWER daily data: peak sun hours and weekly mean temperature.

Temperatures are 2025 data: a 2026 week is matched to the same calendar dates in 2025.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import mean
from typing import Any

# key -> (display name, latitude, longitude)
CITIES: dict[str, tuple[str, float, float]] = {
    "lagos": ("Lagos", 6.52, 3.38),
    "abuja": ("Abuja", 9.08, 7.40),
    "port_harcourt": ("Port Harcourt", 4.82, 7.03),
    "kano": ("Kano", 12.00, 8.52),
    "ibadan": ("Ibadan", 7.38, 3.95),
}
DEFAULT_CITY = "lagos"
DATA_YEAR = 2025
TEMP_LABEL = (
    "Weekly temperature is the NASA POWER daily mean T2M for the same calendar "
    "weeks of 2025 (2025 data, not this year's)."
)


def city_key(city: str) -> str:
    """Map a free-text city (e.g. "Surulere, Lagos") to a cached city key."""
    text = city.lower().replace("-", " ")
    for key, (name, _, _) in CITIES.items():
        if name.lower() in text:
            return key
    return DEFAULT_CITY


def _series(power: dict[str, Any], parameter: str) -> dict[date, float]:
    fill = power.get("header", {}).get("fill_value", -999.0)
    raw = power["properties"]["parameter"][parameter]
    return {
        date(int(k[:4]), int(k[4:6]), int(k[6:8])): float(v)
        for k, v in raw.items()
        if v is not None and float(v) != float(fill)
    }


def peak_sun_hours(power: dict[str, Any]) -> float:
    """Annual mean of daily ALLSKY_SFC_SW_DWN (kWh/m²/day = peak sun hours)."""
    return mean(_series(power, "ALLSKY_SFC_SW_DWN").values())


def _same_date_in(d: date, year: int) -> date:
    try:
        return d.replace(year=year)
    except ValueError:  # 29 Feb
        return d.replace(year=year, day=28)


def weekly_temps(power: dict[str, Any], start_date: date, n_weeks: int) -> list[float | None]:
    """Mean T2M (°C) for each week, using the same calendar dates in 2025."""
    t2m = _series(power, "T2M")
    out: list[float | None] = []
    for w in range(n_weeks):
        days = [_same_date_in(start_date + timedelta(weeks=w, days=d), DATA_YEAR) for d in range(7)]
        vals = [t2m[d] for d in days if d in t2m]
        out.append(mean(vals) if vals else None)
    return out
