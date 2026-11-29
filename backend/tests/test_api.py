"""Every endpoint, every scenario, through FastAPI's TestClient."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

import app.main as main
from app.schemas import (
    BusinessSummary,
    Calibration,
    Certificate,
    ControlChart,
    ErrorResponse,
    Financing,
    Health,
    Portfolio,
    Purchase,
    Rung,
)
from app.store import Store
from engine.finance import annuity_payment

SCENARIOS = ["supermarket", "print_press", "cold_room"]
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch):
    monkeypatch.setattr(main, "store", Store(clock=lambda: NOW))


@pytest.fixture
def client():
    return TestClient(main.app)


def ok(r, model):
    assert r.status_code == 200, r.text
    return TypeAdapter(model).validate_python(r.json())


def err(r, status, code):
    assert r.status_code == status, r.text
    body = ErrorResponse.model_validate(r.json())
    assert body.error.code == code
    return body.error


# --- health, demo, portfolio ------------------------------------------------------


def test_health(client):
    assert ok(client.get("/health"), Health).ok


def test_demo(client):
    demo = ok(client.get("/demo"), list[BusinessSummary])
    assert [(b.id, b.state) for b in demo] == [
        ("supermarket", "drift"), ("print_press", "clean"), ("cold_room", "oversized"),
    ]
    assert all(b.is_synthetic for b in demo)


def test_portfolio(client):
    p = ok(client.get("/portfolio"), Portfolio)
    flag = ok(client.get("/businesses/supermarket/chart"), ControlChart).flags[0]
    assert len(p.businesses) == 3
    assert p.litres_identified == pytest.approx(flag.litres, abs=0.1)
    assert p.naira_identified == pytest.approx(flag.naira, abs=1)


# --- per-scenario GETs ------------------------------------------------------------


@pytest.mark.parametrize("sc", SCENARIOS)
@pytest.mark.parametrize(
    "endpoint, model",
    [
        ("chart", ControlChart),
        ("purchases", list[Purchase]),
        ("ladder", list[Rung]),
        ("financing", Financing),
        ("certificate", Certificate),
    ],
)
def test_get_endpoints(client, sc, endpoint, model):
    ok(client.get(f"/businesses/{sc}/{endpoint}"), model)


@pytest.mark.parametrize("sc, n_flags, readiness", [
    ("supermarket", 1, "fix_waste_first"), ("print_press", 0, "ready"), ("cold_room", 0, "ready"),
])
def test_scenario_outcomes(client, sc, n_flags, readiness):
    chart = ok(client.get(f"/businesses/{sc}/chart"), ControlChart)
    assert len(chart.flags) == n_flags and len(chart.weeks) == 12
    assert all(w.temp_c is not None for w in chart.weeks)
    fin = ok(client.get(f"/businesses/{sc}/financing"), Financing)
    assert fin.readiness == readiness
    assert fin.reasons[-1] == "Illustrative lender terms; the lender sets these"


def test_supermarket_flag_and_receipt(client):
    chart = ok(client.get("/businesses/supermarket/chart"), ControlChart)
    flag = chart.flags[0]
    assert (flag.start_week, flag.detected_week) == (7, 9)
    purchases = ok(client.get("/businesses/supermarket/purchases"), list[Purchase])
    [hard] = [p for p in purchases if p.check.hard_flag]
    assert hard.check.hard_gap_pct == -18.0
    assert hard.check.message == "Receipt says ₦437,500; bank alert says ₦358,750 (−18%)."
    assert flag.purchase_ids[0] == hard.id


def test_cold_room_right_size(client):
    ladder = ok(client.get("/businesses/cold_room/ladder"), list[Rung])
    rs = next(r for r in ladder if r.key == "right_size")
    assert (rs.detail["from_kva"], rs.detail["to_kva"]) == (60, 30)
    assert rs.detail["litres_per_week"] == pytest.approx(133, abs=1)


def test_rounding_at_boundary(client):
    raw = client.get("/businesses/supermarket/chart").json()
    flag = raw["flags"][0]
    assert isinstance(flag["naira"], int) and isinstance(flag["naira_at_detection"], int)
    assert flag["litres"] == round(flag["litres"], 1)
    assert all(isinstance(p["bank_amount"], (int, type(None)))
               for p in client.get("/businesses/supermarket/purchases").json())


def test_certificate(client):
    c = ok(client.get("/businesses/supermarket/certificate"), Certificate)
    assert c.certificate_id.startswith("WS-20261129-")
    assert c.generated_at == NOW
    assert any("Synthetic demo data" in n for n in c.method_notes)
    assert any("2025" in n for n in c.method_notes)
    again = ok(client.get("/businesses/supermarket/certificate"), Certificate)
    assert again.certificate_id == c.certificate_id


# --- ladder and financing params --------------------------------------------------


def test_ladder_cost_overrides(client):
    ladder = ok(
        client.get("/businesses/cold_room/ladder",
                   params={"right_size_capex": 3_000_000, "solar_cost_per_kwp": 900_000}),
        list[Rung],
    )
    by_key = {r.key: r for r in ladder}
    assert by_key["right_size"].payback_months == pytest.approx(
        3_000_000 / by_key["right_size"].naira_per_month, abs=0.1
    )
    assert by_key["solar_daytime"].capex_naira is not None
    assert by_key["right_size"].rank < by_key["solar_daytime"].rank


def test_financing_params(client):
    f = ok(
        client.get("/businesses/cold_room/financing",
                   params={"min_ratio": 1.5, "rate": 30, "tenor": 36, "rung": "right_size", "quote": 2_000_000}),
        Financing,
    )
    assert (f.min_coverage_ratio, f.annual_rate_pct, f.tenor_months) == (1.5, 30, 36)
    assert f.chosen_rung == "right_size"
    assert f.max_affordable_payment == pytest.approx(f.projected_monthly_saving / 1.5, abs=1)
    assert f.coverage_ratio_at_quote == pytest.approx(
        f.projected_monthly_saving / annuity_payment(2_000_000, 30, 36), abs=0.01)
    solar = ok(client.get("/businesses/cold_room/financing", params={"rung": "solar_daytime"}), Financing)
    assert solar.tenor_months == 60


def test_cold_room_finances_right_size(client):
    ladder = ok(client.get("/businesses/cold_room/ladder"), list[Rung])
    rs = next(r for r in ladder if r.key == "right_size")
    assert 6 <= rs.payback_months <= 7 and rs.is_illustrative_cost
    assert [r.key for r in ladder] == ["fuel_control", "right_size", "solar_daytime"]
    f = ok(client.get("/businesses/cold_room/financing"), Financing)
    assert f.chosen_rung == "right_size"
    assert f.tenor_months == 24 and f.annual_rate_pct == 24
    assert f.coverage_ratio_at_quote >= 2
    assert f.readiness == "ready"


def test_supermarket_ranks_solar_above_right_size(client):
    ladder = ok(client.get("/businesses/supermarket/ladder"), list[Rung])
    by_key = {r.key: r for r in ladder}
    assert by_key["solar_daytime"].payback_months < by_key["right_size"].payback_months
    assert by_key["solar_daytime"].rank < by_key["right_size"].rank
    f = ok(client.get("/businesses/supermarket/financing"), Financing)
    assert f.readiness == "fix_waste_first"  # readiness rules unchanged


def test_best_rung_below_minimum_says_what_would_qualify(client):
    f = ok(client.get("/businesses/print_press/financing"), Financing)
    assert f.coverage_ratio_at_quote < f.min_coverage_ratio
    assert any("It would qualify with" in r for r in f.reasons)


@pytest.mark.parametrize("params, field", [
    ({"min_ratio": 0}, "min_ratio"), ({"tenor": 0}, "tenor"), ({"rung": "magic"}, "rung"),
    ({"quote": -5}, "quote"),
])
def test_financing_validation(client, params, field):
    e = err(client.get("/businesses/supermarket/financing", params=params), 422, "validation")
    assert e.field == field


def test_ladder_validation(client):
    err(client.get("/businesses/supermarket/ladder", params={"solar_capex": -1}), 422, "validation")


# --- errors -----------------------------------------------------------------------


@pytest.mark.parametrize("path", [
    "/businesses/nope/chart", "/businesses/nope/purchases", "/businesses/nope/ladder",
    "/businesses/nope/financing", "/businesses/nope/certificate", "/nowhere",
])
def test_not_found(client, path):
    e = err(client.get(path), 404, "not_found")
    assert "field" not in client.get(path).json()["error"]
    assert e.message


def test_reset_unknown_scenario(client):
    err(client.post("/demo/nope/reset"), 404, "not_found")


# --- writes on the demo businesses ------------------------------------------------


@pytest.mark.parametrize("sc", SCENARIOS)
def test_reset_restores_seed(client, sc):
    before = client.get(f"/businesses/{sc}/chart").json()
    client.post(f"/businesses/{sc}/equipment",
                json={"date": "2026-10-20", "description": "Extra freezer", "kw": 2})
    client.post(f"/businesses/{sc}/readings", json={"date": "2026-11-29", "hours": 1})
    assert client.get(f"/businesses/{sc}/chart").json() != before
    summary = ok(client.post(f"/demo/{sc}/reset"), BusinessSummary)
    assert summary.id == sc
    assert client.get(f"/businesses/{sc}/chart").json() == before


def test_equipment_explains_flag(client):
    chart = ok(client.post("/businesses/supermarket/equipment",
                           json={"date": "2026-10-20", "description": "Two chest freezers", "kw": 1.8}),
               ControlChart)
    assert chart.flags[0].load_check.explained_by_load
    assert chart.flags[0].load_check.equipment_changes == ["Two chest freezers"]
    assert ok(client.get("/businesses/supermarket/financing"), Financing).readiness == "ready"


def test_rebaseline_applies_from_next_week(client):
    chart = ok(client.post("/businesses/supermarket/rebaseline",
                           json={"note": "New freezers", "hours_start": 2000, "hours_end": 2005,
                                 "litres_refilled": 24.0}),
               ControlChart)
    assert chart.baseline.lph == pytest.approx(4.8)
    assert len(chart.flags) == 1  # the earlier weeks keep their baseline
    cert = ok(client.get("/businesses/supermarket/certificate"), Certificate)
    assert any("Re-baselined from 2026-11-30: New freezers" in n for n in cert.method_notes)


def test_calibration_replaces_latest_run(client):
    cal = ok(client.post("/businesses/print_press/calibration",
                         json={"hours_start": 100, "hours_end": 104, "litres_refilled": 12.4}),
             Calibration)
    assert cal.baseline_lph == pytest.approx(3.1)
    chart = ok(client.get("/businesses/print_press/chart"), ControlChart)
    assert chart.baseline.lph == pytest.approx(3.1)


@pytest.mark.parametrize("body, field", [
    ({"hours_start": 100, "hours_end": 100, "litres_refilled": 10}, "hours_end"),
    ({"hours_start": 100, "hours_end": 101, "litres_refilled": 10}, "hours_end"),
    ({"hours_start": 100, "hours_end": 104, "litres_refilled": 0}, "litres_refilled"),
    ({"hours_start": 100, "hours_end": 104}, "litres_refilled"),
])
def test_calibration_validation(client, body, field):
    assert err(client.post("/businesses/supermarket/calibration", json=body),
               422, "validation").field == field


def purchase(pid, d, litres, price, bank=None, source="receipt"):
    return {
        "id": pid, "date": d, "litres": litres, "unit_price": price,
        "amount_paid": litres * price, "bank_amount": bank, "source": source,
        "confidence": 0.95, "confirmed": False, "image_url": None,
        "check": {"hard_flag": False, "hard_gap_pct": None, "soft_warning": False,
                  "price_vs_median_pct": None, "message": None},
    }


def test_add_purchases_checks_them(client):
    added = ok(client.post("/businesses/supermarket/purchases", json=[
        purchase("sm-p001", "2026-11-28", 100, 1750, bank=140_000),  # duplicate id -> renamed
        purchase("", "2026-11-28", 50, 2100),
    ]), list[Purchase])
    assert len(added) == 2 and added[0].id != "sm-p001" and added[1].id
    assert all(p.confirmed for p in added)
    assert added[0].check.hard_flag and added[0].check.hard_gap_pct == -20.0
    assert added[1].check.soft_warning
    all_p = ok(client.get("/businesses/supermarket/purchases"), list[Purchase])
    assert {p.id for p in added} <= {p.id for p in all_p}


@pytest.mark.parametrize("body, field", [
    ([purchase("x", "2026-12-25", 100, 1750)], "0.date"),
    ([purchase("x", "2026-11-01", -5, 1750)], "0.litres"),
    ([], None),
])
def test_add_purchases_validation(client, body, field):
    assert err(client.post("/businesses/supermarket/purchases", json=body),
               422, "validation").field == field


def test_reading_validation(client):
    err(client.post("/businesses/cold_room/readings", json={"date": "2027-01-01", "hours": 9000}),
        422, "validation")
    err(client.post("/businesses/cold_room/readings", json={"date": "2026-11-20", "hours": -1}),
        422, "validation")


# --- a new business end to end ----------------------------------------------------


def test_new_business_flow(client):
    s = ok(client.post("/businesses", json={
        "name": "Test Bakery", "city": "Abuja", "sector": "bakery", "kva": 20,
        "fuel_type": "diesel", "price_per_litre": 1800,
    }), BusinessSummary)
    bid = s.id
    assert s.state == "new" and not s.is_synthetic

    err(client.get(f"/businesses/{bid}/chart"), 409, "insufficient_data")
    err(client.get(f"/businesses/{bid}/ladder"), 409, "insufficient_data")
    err(client.get(f"/businesses/{bid}/certificate"), 409, "insufficient_data")
    err(client.post(f"/businesses/{bid}/readings", json={"date": "2026-11-01", "hours": 500}),
        409, "insufficient_data")
    fin = ok(client.get(f"/businesses/{bid}/financing"), Financing)
    assert fin.readiness == "not_enough_data"

    cal = ok(client.post(f"/businesses/{bid}/calibration",
                         json={"hours_start": 495, "hours_end": 500, "litres_refilled": 15}),
             Calibration)
    assert cal.plausibility == "inside"

    # Opening reading, then four weeks of hours and purchases.
    ok(client.post(f"/businesses/{bid}/readings", json={"date": "2026-11-01", "hours": 500}),
       ControlChart)
    for w in range(4):
        day = 2 + 7 * w
        client.post(f"/businesses/{bid}/purchases",
                    json=[purchase("", f"2026-11-{day + 2:02d}", 180, 1800, bank=324_000,
                                   source="bank_alert")])
        chart = ok(client.post(f"/businesses/{bid}/readings",
                               json={"date": f"2026-11-{day + 6:02d}", "hours": 500 + 60 * (w + 1)}),
                   ControlChart)
    assert [w.status for w in chart.weeks] == ["ok"] * 4
    assert chart.weeks[0].intensity == pytest.approx(3.0)
    summary = next(b for b in ok(client.get("/portfolio"), Portfolio).businesses if b.id == bid)
    assert summary.state == "clean"
    assert ok(client.get(f"/businesses/{bid}/financing"), Financing).readiness == "ready"
    ok(client.get(f"/businesses/{bid}/certificate"), Certificate)


@pytest.mark.parametrize("body, field", [
    ({"name": "X", "city": "Lagos", "sector": "s", "kva": 0, "fuel_type": "diesel", "price_per_litre": 1}, "kva"),
    ({"name": "X", "city": "Lagos", "sector": "s", "kva": 20, "fuel_type": "coal", "price_per_litre": 1}, "fuel_type"),
    ({"name": " ", "city": "Lagos", "sector": "s", "kva": 20, "fuel_type": "diesel", "price_per_litre": 1}, "name"),
])
def test_new_business_validation(client, body, field):
    assert err(client.post("/businesses", json=body), 422, "validation").field == field


def test_new_business_rate_limit(client, monkeypatch):
    monkeypatch.setattr("app.store.MAX_NEW_BUSINESSES", 1)
    body = {"name": "A", "city": "Lagos", "sector": "s", "kva": 20, "fuel_type": "diesel",
            "price_per_litre": 1800}
    ok(client.post("/businesses", json=body), BusinessSummary)
    err(client.post("/businesses", json=body), 429, "rate_limited")


# --- extraction stub, CORS ------------------------------------------------------------


def test_extract_requires_consent(client):
    e = err(client.post("/extract", files={"file": ("r.png", b"x", "image/png")}), 400, "validation")
    assert e.message == "Consent is required to read this record."


def test_cors_allows_localhost(client):
    r = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_mocks_match_the_live_api(client, monkeypatch):
    """mocks/ must be what the API returns; rerun scripts/dump_mocks.py if this fails."""
    import json
    from pathlib import Path

    mocks = Path(__file__).resolve().parents[2] / "mocks"
    monkeypatch.setattr(main, "store", Store(clock=lambda: NOW))
    assert json.loads((mocks / "demo.json").read_text()) == client.get("/demo").json()
    for sc in SCENARIOS:
        for ep in ["chart", "purchases", "ladder", "financing", "certificate"]:
            live = client.get(f"/businesses/{sc}/{ep}").json()
            assert json.loads((mocks / f"{ep}.{sc}.json").read_text()) == live, (sc, ep)


def test_unexpected_error_returns_internal_error_model(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret detail: /home/app/engine.py line 42")

    monkeypatch.setattr(main.store, "analyse", boom)
    r = client.get("/businesses/supermarket/chart", headers={"Origin": "http://localhost:3000"})
    e = err(r, 500, "internal")
    assert e.message == "Something went wrong on our side. Try again."
    assert "secret" not in r.text and "Traceback" not in r.text
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
