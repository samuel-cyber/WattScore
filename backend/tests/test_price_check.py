from datetime import date

import pytest

from app.schemas import Purchase, PurchaseCheck
from engine.price_check import check_all, effective_litres, hard_check, soft_check

BLANK = PurchaseCheck(
    hard_flag=False, hard_gap_pct=None, soft_warning=False, price_vs_median_pct=None, message=None
)


def purchase(pid, d, litres, price, bank=None, source="receipt"):
    return Purchase(
        id=pid, date=d, litres=litres, unit_price=price, amount_paid=litres * price,
        bank_amount=bank, source=source, confidence=None, confirmed=True,
        check=BLANK, image_url=None,
    )


WEEK8 = purchase("w8", date(2026, 10, 26), 250, 1750, bank=358_750)


def test_week8_receipt_is_hard_flagged():
    flagged, gap = hard_check(250, 1750, 358_750)
    assert flagged
    assert gap == pytest.approx(-18.0)
    assert effective_litres(WEEK8) == pytest.approx(205.0)


def test_hard_check_tolerance_and_missing():
    assert hard_check(100, 1750, 175_000) == (False, 0.0)
    assert hard_check(100, 1750, 175_000 * 1.019)[0] is False
    assert hard_check(100, 1750, 175_000 * 1.021)[0] is True
    assert hard_check(100, 1750, None) == (False, None)


def test_effective_litres_unflagged_is_claimed():
    assert effective_litres(purchase("a", date(2026, 9, 7), 150, 1750, bank=262_500)) == 150


def test_soft_check():
    assert soft_check(1750, []) == (False, None)
    warn, pct = soft_check(1960, [1740, 1750, 1760])
    assert warn and pct == pytest.approx(12.0)
    assert soft_check(1800, [1740, 1750, 1760])[0] is False


def test_check_all_sorts_by_date_and_uses_trailing_median():
    ps = [
        purchase("d", date(2026, 9, 20), 100, 1960),
        purchase("a", date(2026, 9, 7), 100, 1740),
        purchase("c", date(2026, 9, 15), 100, 1760),
        purchase("b", date(2026, 9, 10), 100, 1750),
        WEEK8,
    ]
    out = check_all(ps)
    assert [p.id for p in out] == ["a", "b", "c", "d", "w8"]
    assert out[0].check.price_vs_median_pct is None
    assert out[3].check.soft_warning
    assert out[3].check.message == "Price 12% above your recent median."
    w8 = out[4].check
    assert w8.hard_flag and w8.hard_gap_pct == pytest.approx(-18.0)
    assert w8.message == "Receipt says ₦437,500; bank alert says ₦358,750 (−18%)."
