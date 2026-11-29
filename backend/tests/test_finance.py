from datetime import date, timedelta

import pytest

from app.schemas import Purchase, PurchaseCheck
from engine.calibration import compute_calibration
from engine.cusum import extract_flags, run_cusum
from engine.fuel_curve import build_generator
from engine.finance import (
    annuity_payment,
    default_rung,
    financing,
    max_principal,
    tenor_needed,
    verified_monthly_spend,
)
from engine.ladder import build_ladder, rung_fuel_control, rung_right_size, rung_solar_daytime
from tests.conftest import START

BLANK = PurchaseCheck(
    hard_flag=False, hard_gap_pct=None, soft_warning=False, price_vs_median_pct=None, message=None
)


def buy(n, d, litres, price=1750, bank=True, source=None):
    amount = litres * price
    return Purchase(
        id=f"p{n}", date=d, litres=litres, unit_price=price, amount_paid=amount,
        bank_amount=amount if bank else None,
        source=source or ("bank_alert" if bank else "receipt"),
        confidence=None, confirmed=True, check=BLANK, image_url=None,
    )


def weekly_purchases(weeks, scale=1.0):
    out = []
    for w in weeks:
        d = w.start_date + timedelta(days=2)
        out.append(buy(f"{w.week}a", d, w.litres * 0.7 * scale))
        out.append(buy(f"{w.week}b", d, w.litres * 0.3 * scale, bank=False))
    return out


@pytest.mark.parametrize("principal, rate, months", [(2_000_000, 24, 24), (5e6, 0, 12), (1e6, 36, 60)])
def test_annuity_and_max_principal_invert(principal, rate, months):
    pmt = annuity_payment(principal, rate, months)
    assert max_principal(pmt, rate, months) == pytest.approx(principal)
    assert annuity_payment(max_principal(pmt, rate, months), rate, months) == pytest.approx(pmt)


def test_annuity_known_value():
    # 1,000,000 at 24%/yr (2%/month) over 12 months
    assert annuity_payment(1_000_000, 24, 12) == pytest.approx(94_559.60, abs=0.01)


def test_verified_spend_splits_bank_and_cash(gen40, supermarket_weeks):
    ps = weekly_purchases(supermarket_weeks)
    ps.append(buy("ledger", START, 100, bank=False, source="ledger"))  # not verified
    spend = verified_monthly_spend(ps, supermarket_weeks, gen40, 1750)
    total = sum(w.litres for w in supermarket_weeks) * 1750
    assert spend["bank_verified"] == pytest.approx(total * 0.7 * 4.33 / 12)
    assert spend["receipted_cash"] == pytest.approx(total * 0.3 * 4.33 / 12)
    assert not spend["capped"]


def test_physics_cap_triggers_when_spend_is_inflated_3x(gen40, supermarket_weeks):
    ps = weekly_purchases(supermarket_weeks, scale=3.0)
    spend = verified_monthly_spend(ps, supermarket_weeks, gen40, 1750)
    assert spend["capped"]
    assert spend["physics_cap_monthly"] == pytest.approx(9.792 * 77 * 4.33 * 1750)
    assert spend["verified_monthly_spend"] == spend["physics_cap_monthly"]


def _supermarket(gen40, supermarket_weeks, equipment=()):
    cal = compute_calibration(1000, 1005, 21.5, gen40)
    weeks = run_cusum(supermarket_weeks, 4.3, 0.215)
    flags = extract_flags(weeks, 4.3, 1750, [], list(equipment), "retail with cooling")
    ladder = build_ladder([
        rung_fuel_control(flags, weeks, 1750),
        rung_right_size(gen40, cal.implied_load_kw, 77, 1750, "retail with cooling"),
    ])
    return cal, weeks, flags, ladder


def test_supermarket_is_fix_waste_first(gen40, supermarket_weeks):
    cal, weeks, flags, ladder = _supermarket(gen40, supermarket_weeks)
    f = financing(gen40, cal, weeks, flags, ladder, weekly_purchases(weeks), 1750)
    assert f.readiness == "fix_waste_first"
    assert f.chosen_rung == "right_size"
    assert f.max_affordable_payment == pytest.approx(f.projected_monthly_saving / 1.3)
    assert f.tenor_months == 24
    assert f.max_principal == pytest.approx(max_principal(f.max_affordable_payment, 24, 24))
    assert f.coverage_ratio_at_quote == pytest.approx(
        f.projected_monthly_saving / annuity_payment(6_500_000, 24, 24))
    assert f.reasons[-1] == "Illustrative lender terms; the lender sets these"


def test_equipment_makes_supermarket_ready(gen40, supermarket_weeks):
    from app.schemas import EquipmentInput

    eq = [EquipmentInput(date=date(2026, 10, 20), description="Two chest freezers", kw=1.8)]
    cal, weeks, flags, ladder = _supermarket(gen40, supermarket_weeks, eq)
    f = financing(gen40, cal, weeks, flags, ladder, weekly_purchases(weeks), 1750)
    assert f.readiness == "ready"


def test_not_enough_data(gen40, supermarket_weeks):
    weeks = supermarket_weeks[:3]
    f = financing(gen40, None, weeks, [], [], [], 1750)
    assert f.readiness == "not_enough_data"
    assert f.projected_monthly_saving == 0


def test_quote_coverage(gen40, supermarket_weeks):
    cal, weeks, flags, ladder = _supermarket(gen40, supermarket_weeks)
    f = financing(gen40, cal, weeks, flags, ladder, [], 1750, rate=24, tenor=24, quote=3_000_000)
    expected = f.projected_monthly_saving / annuity_payment(3_000_000, 24, 24)
    assert f.coverage_ratio_at_quote == pytest.approx(expected)
    assert expected < 1.3
    assert any("below the lender's minimum" in r for r in f.reasons)


@pytest.mark.parametrize("principal, rate, payment", [(6_500_000, 24, 400_000), (1e6, 0, 1e5), (3e7, 24, 1e6)])
def test_tenor_needed_is_the_smallest_tenor_that_works(principal, rate, payment):
    n = tenor_needed(principal, rate, payment)
    assert annuity_payment(principal, rate, n) <= payment + 1e-6
    assert n == 1 or annuity_payment(principal, rate, n - 1) > payment


def test_tenor_needed_none_when_payment_never_clears_interest():
    assert tenor_needed(10_000_000, 24, 200_000) is None  # 2%/month interest is 200,000


def _rungs():
    gen = build_generator(60)
    return build_ladder([
        rung_right_size(gen, 12.0, 168, 1750, "cold storage"),
        rung_solar_daytime(12.0, 10, 4.54, 4.86, 1750, hours_week=168),
    ])


def test_default_rung_has_the_highest_coverage():
    ladder = _rungs()
    assert default_rung(ladder, 24) == "right_size"
    # Each rung is judged at its own default tenor (right-size 24, solar 60 months).
    by_key = {r.key: r for r in ladder}
    rs = by_key["right_size"].naira_per_month / annuity_payment(by_key["right_size"].capex_naira, 24, 24)
    so = by_key["solar_daytime"].naira_per_month / annuity_payment(by_key["solar_daytime"].capex_naira, 24, 60)
    assert rs > so


def test_default_rung_without_costs_falls_back_to_right_size():
    assert default_rung([], 24) == "right_size"


def test_solar_uses_60_month_default_tenor(gen40, supermarket_weeks):
    cal, weeks, flags, _ = _supermarket(gen40, supermarket_weeks)
    ladder = build_ladder([rung_solar_daytime(cal.implied_load_kw, 8, 4.54, 4.3, 1750, hours_week=77)])
    f = financing(gen40, cal, weeks, flags, ladder, [], 1750, rung="solar_daytime")
    assert f.tenor_months == 60
    assert any("Arnergy (TechCrunch, Apr 2025)" in r for r in f.reasons)
    explicit = financing(gen40, cal, weeks, flags, ladder, [], 1750, rung="solar_daytime", tenor=36)
    assert explicit.tenor_months == 36
    assert not any("Arnergy" in r for r in explicit.reasons)


def test_below_minimum_gives_the_tenor_that_would_qualify(gen40, supermarket_weeks):
    cal, weeks, flags, ladder = _supermarket(gen40, supermarket_weeks)
    f = financing(gen40, cal, weeks, flags, ladder, [], 1750, rung="right_size", quote=2_400_000)
    assert f.coverage_ratio_at_quote < 1.3
    [reason] = [r for r in f.reasons if "below the lender's minimum" in r]
    need = tenor_needed(2_400_000, 24, f.max_affordable_payment)
    assert f"It would qualify with a tenor of about {need} months at 24%" in reason
    assert f"a cost of at most ₦{round(f.max_principal):,} over 24 months" in reason


def test_below_minimum_when_no_tenor_works(gen40, supermarket_weeks):
    # The affordable payment is below one month's interest on N6.5m at 24%.
    cal, weeks, flags, ladder = _supermarket(gen40, supermarket_weeks)
    f = financing(gen40, cal, weeks, flags, ladder, [], 1750, rung="right_size")
    assert f.max_affordable_payment < 6_500_000 * 0.02
    [reason] = [r for r in f.reasons if "below the lender's minimum" in r]
    assert "No tenor works at 24%; it would qualify at a cost of at most" in reason
