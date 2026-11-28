from datetime import date, timedelta

import pytest

from app.schemas import Purchase, PurchaseCheck, ReadingInput
from engine.weeks import build_weeks
from tests.conftest import START

BLANK = PurchaseCheck(
    hard_flag=False, hard_gap_pct=None, soft_warning=False, price_vs_median_pct=None, message=None
)


def buy(pid, d, litres, price=1750, bank=None):
    return Purchase(
        id=pid, date=d, litres=litres, unit_price=price, amount_paid=litres * price,
        bank_amount=bank, source="receipt", confidence=None, confirmed=True,
        check=BLANK, image_url=None,
    )


def sunday(week: int) -> date:
    """Last day of `week` (week 0 = the day before START)."""
    return START + timedelta(days=7 * week - 1)


def readings(n_weeks, hours=77.0, skip=()):
    return [
        ReadingInput(date=sunday(w), hours=1005 + hours * w)
        for w in range(n_weeks + 1)
        if w not in skip
    ]


def test_litres_hours_intensity_and_rolling4(gen40):
    ps = [buy(f"p{w}", START + timedelta(weeks=w - 1, days=2), 330 + w) for w in range(1, 6)]
    weeks = build_weeks(ps, readings(5), START, 5, None, gen=gen40)
    assert [w.status for w in weeks] == ["ok"] * 5
    assert weeks[0].litres == 331 and weeks[0].hours == 77
    assert weeks[0].intensity == pytest.approx(331 / 77)
    assert weeks[2].rolling4 is None
    assert weeks[3].rolling4 == pytest.approx((331 + 332 + 333 + 334) / (4 * 77))
    assert weeks[4].rolling4 == pytest.approx((332 + 333 + 334 + 335) / (4 * 77))


def test_week8_receipt_counts_effective_litres(gen40):
    d = START + timedelta(weeks=7, days=1)
    ps = [buy("w8", d, 250, 1750, bank=358_750), buy("w8b", d, 170, 1750, bank=297_500)]
    weeks = build_weeks(ps, readings(8), START, 8, None, gen=gen40)
    assert weeks[7].litres == pytest.approx(375)


def test_missing_reading_is_insufficient_data(gen40):
    ps = [buy(f"p{w}", START + timedelta(weeks=w - 1), 330) for w in range(1, 7)]
    weeks = build_weeks(ps, readings(6, skip={3}), START, 6, None, gen=gen40)
    # week 3 has no closing reading; week 4's opening reading is missing too
    assert [w.status for w in weeks] == ["ok", "ok", "insufficient_data", "insufficient_data", "ok", "ok"]
    assert weeks[2].intensity is None
    assert weeks[4].rolling4 is None  # window contains a non-ok week


def test_over_capacity_week_is_input_error(gen40):
    # 9.792 L/h * 77 h * 1.05 = 791.7 L is the most a 40 kVA set can burn in 77 h
    ps = [buy("ok", START, 790), buy("big", START + timedelta(weeks=1), 800)]
    weeks = build_weeks(ps, readings(2), START, 2, None, gen=gen40)
    assert [w.status for w in weeks] == ["ok", "input_error"]
    assert weeks[1].intensity is None


def test_tank_delta_is_subtracted(gen40):
    rs = [
        ReadingInput(date=sunday(0), hours=1005, dip_cm=40),
        ReadingInput(date=sunday(1), hours=1082, dip_cm=80),  # tank went from half to full
    ]
    tank = (40.0, 150.0)
    full = 3.141592653589793 * 40 * 40 * 150 / 1000
    weeks = build_weeks([buy("p", START, 700)], rs, START, 1, None, gen=gen40, tank=tank)
    assert weeks[0].litres == pytest.approx(700 - full / 2)


def test_temps_are_attached(gen40):
    weeks = build_weeks([], readings(2), START, 2, [27.1, None], gen=gen40)
    assert [w.temp_c for w in weeks] == [27.1, None]
