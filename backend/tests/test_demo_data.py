"""The committed demo data must produce the expected outcomes through the engine."""

import json
from datetime import date
from pathlib import Path

import pytest

from app.schemas import EquipmentInput
from engine.inputs import BusinessInputs, CalibrationRun
from engine.pipeline import analyse, series_dates
from engine.price_check import effective_litres

DATA = Path(__file__).resolve().parents[1] / "data"


def load(scenario: str) -> BusinessInputs:
    return BusinessInputs.model_validate_json((DATA / "demo" / f"{scenario}.json").read_text())


@pytest.fixture(scope="module")
def lagos():
    return json.loads((DATA / "cache" / "power_lagos.json").read_text())


def test_supermarket(lagos):
    a = analyse(load("supermarket"), lagos)
    assert all(w.status == "ok" for w in a.weeks) and len(a.weeks) == 12
    [flag] = a.flags
    assert (flag.start_week, flag.detected_week) == (7, 9)
    assert not flag.load_check.explained_by_load
    assert flag.causes[0] == "higher business load or seasonal heat"
    [hard] = [p for p in a.purchases if p.check.hard_flag]
    assert effective_litres(hard) == pytest.approx(205)
    assert hard.id in flag.purchase_ids[:1]
    assert a.summary.state == "drift"
    assert a.financing().readiness == "fix_waste_first"
    assert all(w.temp_c is not None for w in a.weeks)


def test_print_press(lagos):
    a = analyse(load("print_press"), lagos)
    assert a.flags == []
    assert a.summary.state == "clean"
    assert a.summary.headline == "No anomaly found"
    assert a.financing().readiness == "ready"


def test_cold_room(lagos):
    a = analyse(load("cold_room"), lagos)
    assert a.flags == []
    assert a.calibration.implied_load_pct == pytest.approx(25, abs=0.5)
    rs = next(r for r in a.ladder if r.key == "right_size")
    assert (rs.detail["from_kva"], rs.detail["to_kva"]) == (60, 30)
    assert rs.detail["litres_per_week"] == pytest.approx(133, abs=1)
    assert a.summary.state == "oversized"


def test_all_demo_data_is_synthetic():
    for sc in ["supermarket", "print_press", "cold_room"]:
        assert load(sc).is_synthetic


def test_equipment_explains_supermarket_flag(lagos):
    inputs = load("supermarket")
    inputs.equipment.append(
        EquipmentInput(date=date(2026, 10, 20), description="Two chest freezers", kw=1.8)
    )
    a = analyse(inputs, lagos)
    assert a.flags[0].load_check.explained_by_load
    assert a.summary.state != "drift"
    assert a.financing().readiness == "ready"


def test_rebaseline_starts_a_new_segment(lagos):
    inputs = load("supermarket")
    inputs.calibrations.append(
        CalibrationRun(hours_start=1, hours_end=6, litres_refilled=24.0,
                       effective_from=date(2026, 10, 19), note="New freezers")
    )
    a = analyse(inputs, lagos)
    assert a.baseline.lph == pytest.approx(4.8)
    assert a.flags == []
    assert not any(w.flagged for w in a.weeks if w.week >= 7)
    assert any("Re-baselined from 2026-10-19" in n for n in a.notes)


def test_new_business_series_dates():
    inputs = load("print_press").model_copy(update={"start_date": None})
    start, n = series_dates(inputs)
    assert start == date(2026, 9, 7) and n == 12
