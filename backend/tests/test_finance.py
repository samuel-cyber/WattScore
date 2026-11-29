from datetime import date, timedelta

import pytest

from app.schemas import Purchase, PurchaseCheck
from engine.calibration import compute_calibration
from engine.cusum import extract_flags, run_cusum
from engine.finance import annuity_payment, financing, max_principal, verified_monthly_spend
from engine.ladder import build_ladder, rung_fuel_control, rung_right_size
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
    assert f.max_principal == pytest.approx(max_principal(f.max_affordable_payment, 24, 24))
    assert f.coverage_ratio_at_quote is None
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
