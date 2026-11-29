"""Fetch NASA POWER daily irradiance and temperature for 2025 and cache it.

One GET per city to the daily point endpoint (community RE). The app never calls
NASA at request time; it only reads backend/data/cache/power_{city}.json.

Run from the repo root:  python scripts/fetch_nasa_power.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from engine.weather import CITIES, peak_sun_hours  # noqa: E402

CACHE = ROOT / "backend" / "data" / "cache"
URL = "https://power.larc.nasa.gov/api/temporal/daily/point"


def fetch(lat: float, lon: float) -> dict:
    params = {
        "parameters": "ALLSKY_SFC_SW_DWN,T2M",
        "community": "RE",
        "latitude": lat,
        "longitude": lon,
        "start": "20250101",
        "end": "20251231",
        "format": "JSON",
    }
    for attempt in range(3):
        try:
            r = httpx.get(URL, params=params, timeout=90)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            if attempt == 2:
                raise
            print(f"  retrying after {e!r}")
            time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    for key, (name, lat, lon) in CITIES.items():
        data = fetch(lat, lon)
        days = data["properties"]["parameter"]["T2M"]
        assert len(days) == 365, (key, len(days))
        path = CACHE / f"power_{key}.json"
        path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        print(f"{name:14s} peak sun hours {peak_sun_hours(data):.2f} kWh/m²/day -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
