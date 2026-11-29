import json
from datetime import date
from pathlib import Path

import pytest

from engine.weather import CITIES, city_key, peak_sun_hours, weekly_temps

CACHE = Path(__file__).resolve().parents[1] / "data" / "cache"


def fake_power(days: dict[str, float], sw: dict[str, float]) -> dict:
    return {"header": {"fill_value": -999.0},
            "properties": {"parameter": {"T2M": days, "ALLSKY_SFC_SW_DWN": sw}}}


def test_city_key():
    assert city_key("Surulere, Lagos") == "lagos"
    assert city_key("Port Harcourt") == "port_harcourt"
    assert city_key("Somewhere else") == "lagos"


def test_peak_sun_hours_skips_fill_values():
    p = fake_power({}, {"20250101": 4.0, "20250102": 6.0, "20250103": -999.0})
    assert peak_sun_hours(p) == pytest.approx(5.0)


def test_weekly_temps_use_same_calendar_dates_in_2025():
    days = {f"202509{d:02d}": float(d) for d in range(7, 21)}
    p = fake_power(days, {})
    temps = weekly_temps(p, date(2026, 9, 7), 3)
    assert temps[0] == pytest.approx(10.0)  # mean of 7..13
    assert temps[1] == pytest.approx(17.0)  # mean of 14..20
    assert temps[2] is None


@pytest.mark.parametrize("key", list(CITIES))
def test_cached_cities_are_complete(key):
    p = json.loads((CACHE / f"power_{key}.json").read_text())
    assert len(p["properties"]["parameter"]["T2M"]) == 365
    assert 3.0 < peak_sun_hours(p) < 7.5
