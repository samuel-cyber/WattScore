import json
from datetime import date
from pathlib import Path

import pytest

from app.schemas import EquipmentInput
from engine.cusum import estimate_sigma, extract_flags, run_cusum
from tests.conftest import SUPERMARKET_INTENSITY, make_weeks

I0 = 4.3
# CUSUM values in the committed supermarket mock (rounded to 3 dp there).
MOCK_CHART = Path(__file__).resolve().parents[2] / "mocks" / "chart.supermarket.json"
EXPECTED_CUSUM = [w["cusum"] for w in json.loads(MOCK_CHART.read_text())["weeks"]]


def test_sigma_uses_floor():
    assert estimate_sigma(SUPERMARKET_INTENSITY[:6], I0) == pytest.approx(0.215)
    assert estimate_sigma([4.0, 5.0], I0) == pytest.approx(0.7071, abs=1e-4)
    assert estimate_sigma([4.3], I0) == pytest.approx(0.215)


def test_supermarket_cusum(supermarket_weeks):
    weeks = run_cusum(supermarket_weeks, I0, 0.215)
    assert [w.cusum for w in weeks] == pytest.approx(EXPECTED_CUSUM, abs=5e-4)
    assert [w.week for w in weeks if w.flagged] == [9, 10, 11, 12]


def test_supermarket_flag(supermarket_weeks):
    weeks = run_cusum(supermarket_weeks, I0, 0.215)
    [flag] = extract_flags(weeks, I0, 1750, [], [], "retail with cooling")
    assert flag.start_week == 7
    assert flag.detected_week == 9
    assert flag.litres == pytest.approx(3.21 * 77)  # weeks 7-12
    assert flag.litres_at_detection == pytest.approx(1.55 * 77)  # weeks 7-9
    assert flag.naira == pytest.approx(flag.litres * 1750)
    assert flag.naira_at_detection == pytest.approx(flag.litres_at_detection * 1750)
    assert flag.co2_kg == pytest.approx(flag.litres * 2.68)
    assert flag.causes[0] == "higher business load or seasonal heat"
    assert not flag.load_check.explained_by_load


def test_clean_series_has_no_flags():
    weeks = run_cusum(make_weeks([2.985, 3.0, 2.97] * 4, 54), 2.985, 0.15)
    assert not any(w.flagged for w in weeks)
    assert extract_flags(weeks, 2.985, 1750, [], [], "printing") == []


def test_equipment_in_week_7_explains_the_flag(supermarket_weeks):
    weeks = run_cusum(supermarket_weeks, I0, 0.215)
    eq = [EquipmentInput(date=date(2026, 10, 20), description="New chest freezer", kw=1.5)]
    [flag] = extract_flags(weeks, I0, 1750, [], eq, "retail with cooling")
    assert flag.load_check.explained_by_load
    assert flag.load_check.equipment_changes == ["New chest freezer"]


def test_heat_explains_flag_only_with_cooling(supermarket_weeks):
    weeks = [
        w.model_copy(update={"temp_c": 27.0 if w.week < 7 else 29.0}) for w in supermarket_weeks
    ]
    weeks = run_cusum(weeks, I0, 0.215)
    [cooled] = extract_flags(weeks, I0, 1750, [], [], "retail with cooling")
    [plain] = extract_flags(weeks, I0, 1750, [], [], "printing")
    assert cooled.load_check.temp_anomaly_c == pytest.approx(2.0)
    assert cooled.load_check.explained_by_load
    assert not plain.load_check.explained_by_load


def test_non_ok_weeks_carry_cusum_and_are_not_flagged(supermarket_weeks):
    weeks = list(supermarket_weeks)
    weeks[8] = weeks[8].model_copy(update={"status": "insufficient_data", "intensity": None})
    out = run_cusum(weeks, I0, 0.215)
    assert out[8].cusum == out[7].cusum
    assert not out[8].flagged
