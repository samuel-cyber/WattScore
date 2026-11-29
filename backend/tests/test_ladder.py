import pytest

from engine.calibration import compute_calibration
from engine.cusum import extract_flags, run_cusum
from engine.fuel_curve import build_generator
from engine.ladder import (
    build_ladder,
    right_size_kva,
    rung_fuel_control,
    rung_right_size,
    rung_solar_daytime,
)


def test_cold_room_right_size_60_to_30_saves_133_l_per_week():
    gen = build_generator(60)
    cal = compute_calibration(2000, 2006, 4.86 * 6, gen)  # I0 = 4.86 L/h
    assert cal.implied_load_pct == pytest.approx(25)
    rung = rung_right_size(gen, cal.implied_load_kw, 168, 1750, "cold storage")
    assert rung.detail["to_kva"] == 30
    assert rung.detail["litres_per_week"] == pytest.approx(133, abs=0.5)
    assert rung.litres_per_month == pytest.approx(133.06 * 4.33, abs=1)
    assert rung.capex_naira == 6_500_000 and rung.is_illustrative_cost
    assert 6 <= rung.payback_months <= 7


def test_supermarket_right_size_40_to_30(gen40):
    rung = rung_right_size(gen40, 11.883, 77, 1750, "retail with cooling")
    assert rung.detail["to_kva"] == 30
    assert rung.detail["litres_per_week"] == pytest.approx(0.264 * 77)


def test_headroom_depends_on_cooling():
    assert right_size_kva(9.0, 0.8, 1.25) == 15
    assert right_size_kva(9.0, 0.8, 2.0) == 25
    assert right_size_kva(200, 0.8, 2.0) is None


def test_already_right_sized_saves_nothing():
    gen = build_generator(15)
    rung = rung_right_size(gen, 9.0, 54, 1750, "printing")
    assert rung.naira_per_month == 0 and rung.detail["to_kva"] == 15


def test_quote_gives_payback(gen40):
    rung = rung_right_size(gen40, 11.883, 77, 1750, "retail with cooling", capex=1_540_000)
    assert rung.payback_months == pytest.approx(1_540_000 / rung.naira_per_month)


def test_fuel_control_uses_active_flag(supermarket_weeks):
    weeks = run_cusum(supermarket_weeks, 4.3, 0.215)
    flags = extract_flags(weeks, 4.3, 1750, [], [], "retail with cooling")
    rung = rung_fuel_control(flags, weeks, 1750)
    assert rung.detail["flag_weeks"] == 6
    assert rung.litres_per_month == pytest.approx(flags[0].litres / 6 * 4.33)
    assert rung.payback_months == 0


def test_fuel_control_without_flag_claims_nothing(supermarket_weeks):
    weeks = run_cusum(supermarket_weeks[:6], 4.3, 0.215)
    rung = rung_fuel_control([], weeks, 1750)
    assert rung.naira_per_month == 0 and rung.payback_months is None


def test_solar_default_cost_is_illustrative_with_payback_range():
    rung = rung_solar_daytime(12.0, 10, 4.5, 4.86, 1750, days_per_week=7)
    kwp = 12.0 * 10 / (4.5 * 0.75)
    assert rung.detail["kwp"] == pytest.approx(kwp)
    assert rung.capex_naira == pytest.approx(kwp * 1_400_000)
    assert rung.is_illustrative_cost
    assert rung.litres_per_month == pytest.approx(70 * 4.86 * 4.33)
    assert rung.payback_months == pytest.approx(kwp * 1_400_000 / rung.naira_per_month)
    assert rung.detail["payback_months_low"] == pytest.approx(kwp * 600_000 / rung.naira_per_month)
    assert rung.detail["payback_months_high"] == pytest.approx(kwp * 1_900_000 / rung.naira_per_month)
    text = " ".join(rung.assumptions)
    assert "MIMAH, Commercial Solar Installation Cost in Nigeria (2026), 10 kWp band: N1.4m-N1.9m per kWp" in text
    assert "Mars Solar Group, Diesel vs Solar Cost in Nigeria 2026, N600k-N900k per kW" in text


def test_solar_user_costs_are_not_illustrative():
    quoted = rung_solar_daytime(12.0, 10, 4.5, 4.86, 1750, capex=20_000_000)
    assert quoted.capex_naira == 20_000_000 and not quoted.is_illustrative_cost
    per_kwp = rung_solar_daytime(12.0, 10, 4.5, 4.86, 1750, cost_per_kwp=900_000)
    assert per_kwp.capex_naira == pytest.approx(per_kwp.detail["kwp"] * 900_000)
    assert not per_kwp.is_illustrative_cost


def test_cold_room_right_size_beats_solar_on_payback():
    gen = build_generator(60)
    rs = rung_right_size(gen, 12.0, 168, 1750, "cold storage", capex=3_000_000)
    so = rung_solar_daytime(12.0, 10, 4.54, 4.86, 1750, capex=40_000_000)
    ranked = build_ladder([so, rs])
    assert [r.key for r in ranked] == ["right_size", "solar_daytime"]
    assert [r.rank for r in ranked] == [1, 2]


def test_ladder_puts_zero_capex_first_and_null_payback_last(gen40, supermarket_weeks):
    # Solar has an (illustrative) payback; right-size has no cost yet, so it ranks last.
    weeks = run_cusum(supermarket_weeks, 4.3, 0.215)
    flags = extract_flags(weeks, 4.3, 1750, [], [], "retail with cooling")
    ladder = build_ladder([
        rung_solar_daytime(11.9, 8, 4.5, 4.3, 1750),
        rung_right_size(gen40, 11.9, 77, 1750, "retail with cooling"),
        rung_fuel_control(flags, weeks, 1750),
    ])
    assert [r.key for r in ladder] == ["fuel_control", "solar_daytime", "right_size"]


def test_zero_capex_ranks_first_even_without_saving(gen40, supermarket_weeks):
    weeks = run_cusum(supermarket_weeks[:6], 4.3, 0.215)
    ladder = build_ladder([
        rung_solar_daytime(11.9, 8, 4.5, 4.3, 1750),
        rung_fuel_control([], weeks, 1750),
    ])
    assert [r.key for r in ladder] == ["fuel_control", "solar_daytime"]


def test_right_size_default_cost_scales_by_kva_and_has_a_range():
    gen = build_generator(20)
    rung = rung_right_size(gen, 9.0, 54, 1750, "printing")  # 20 -> 15 kVA
    assert rung.detail["to_kva"] == 15
    assert rung.capex_naira == pytest.approx(3_250_000)
    assert rung.is_illustrative_cost
    assert rung.detail["payback_months_low"] == pytest.approx(2_750_000 / rung.naira_per_month)
    assert rung.detail["payback_months_high"] == pytest.approx(4_250_000 / rung.naira_per_month)
    text = " ".join(rung.assumptions)
    assert "Titanium Power Solutions, Perkins 30kVA soundproof diesel generator listing, NGN 6,500,000" in text
    assert "Scaled linearly by kVA from the 30 kVA price" in text
    assert "Resale value of the old generator is not counted" in text
    assert "Paykobo, Cummins 30 kVA listing" in text and "Zit Nigeria, Perkins UK 30kVA listing" in text


def test_right_size_30_kva_is_not_scaled(gen40):
    rung = rung_right_size(gen40, 11.883, 77, 1750, "retail with cooling")
    assert rung.capex_naira == 6_500_000
    assert not any("Scaled linearly" in a for a in rung.assumptions)


def test_right_size_quote_is_not_illustrative(gen40):
    rung = rung_right_size(gen40, 11.883, 77, 1750, "retail with cooling", capex=5_000_000)
    assert rung.capex_naira == 5_000_000 and not rung.is_illustrative_cost
    assert "Resale value of the old generator is not counted" in rung.assumptions


def test_solar_states_its_default_tenor():
    rung = rung_solar_daytime(12.0, 10, 4.5, 4.86, 1750)
    assert any("Arnergy (TechCrunch, Apr 2025)" in a for a in rung.assumptions)


def test_quotes_drop_the_illustrative_payback_range(gen40):
    rs = rung_right_size(gen40, 11.883, 77, 1750, "retail with cooling", capex=5_000_000)
    assert "payback_months_low" not in rs.detail and "payback_months_high" not in rs.detail
    assert not any("Payback range" in a for a in rs.assumptions)
    for kw in ({"capex": 30_000_000}, {"cost_per_kwp": 900_000}):
        solar = rung_solar_daytime(12.0, 10, 4.5, 4.86, 1750, **kw)
        assert not solar.is_illustrative_cost
        assert "payback_months_low" not in solar.detail
