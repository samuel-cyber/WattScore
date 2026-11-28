"""Price checks: receipts against bank alerts (hard), and against recent prices (soft)."""

from __future__ import annotations

import statistics

from app.schemas import Purchase, PurchaseCheck

HARD_TOL = 0.02
SOFT_TOL = 0.10
SOFT_WINDOW = 3


def _naira(x: float) -> str:
    return f"₦{round(x):,}"


def hard_check(
    litres: float | None,
    unit_price: float | None,
    bank_amount: float | None,
    tol: float = HARD_TOL,
) -> tuple[bool, float | None]:
    """(hard_flag, hard_gap_pct).

    hard_gap_pct = (bank_amount - receipt_amount) / receipt_amount * 100, where
    receipt_amount = litres * unit_price. Flag when |hard_gap_pct| > tol * 100.
    Returns (False, None) when any input is missing.
    """
    if litres is None or unit_price is None or bank_amount is None:
        return False, None
    receipt_amount = litres * unit_price
    if receipt_amount <= 0:
        return False, None
    gap_pct = 100 * (bank_amount - receipt_amount) / receipt_amount
    return abs(gap_pct) > tol * 100, gap_pct


def effective_litres(p: Purchase) -> float | None:
    """bank_amount / unit_price when the receipt is hard-flagged, else the claimed litres."""
    flagged, _ = hard_check(p.litres, p.unit_price, p.bank_amount)
    if flagged:
        assert p.bank_amount is not None and p.unit_price  # implied by the flag
        return p.bank_amount / p.unit_price
    return p.litres


def effective_price(p: Purchase) -> float | None:
    """Naira actually paid per litre actually counted (bank amount wins over the receipt)."""
    litres = effective_litres(p)
    if not litres:
        return None
    paid = p.bank_amount if p.bank_amount is not None else p.amount_paid
    if paid is None and p.unit_price is not None and p.litres is not None:
        paid = p.litres * p.unit_price
    return None if paid is None else paid / litres


def soft_check(
    eff_price: float, recent_prices: list[float], tol: float = SOFT_TOL
) -> tuple[bool, float | None]:
    """(soft_warning, price_vs_median_pct) against the median of `recent_prices`.

    Returns (False, None) when there are no recent prices.
    """
    if not recent_prices:
        return False, None
    median = statistics.median(recent_prices)
    pct = 100 * (eff_price - median) / median
    return abs(pct) > tol * 100, pct


def check_all(purchases: list[Purchase]) -> list[Purchase]:
    """Fill `check` on every purchase, in date order, using a trailing 3-purchase median."""
    out: list[Purchase] = []
    prices: list[float] = []
    for p in sorted(purchases, key=lambda p: p.date):
        hard, gap = hard_check(p.litres, p.unit_price, p.bank_amount)
        price = effective_price(p)
        soft, vs_median = (False, None)
        if price is not None:
            soft, vs_median = soft_check(price, prices[-SOFT_WINDOW:])
            prices.append(price)

        message = None
        if hard:
            assert gap is not None and p.litres is not None and p.unit_price is not None
            sign = "−" if gap < 0 else "+"
            message = (
                f"Receipt says {_naira(p.litres * p.unit_price)}; "
                f"bank alert says {_naira(p.bank_amount or 0)} ({sign}{abs(gap):.0f}%)."
            )
        elif soft:
            assert vs_median is not None
            direction = "above" if vs_median > 0 else "below"
            message = f"Price {abs(vs_median):.0f}% {direction} your recent median."

        out.append(
            p.model_copy(
                update={
                    "check": PurchaseCheck(
                        hard_flag=hard,
                        hard_gap_pct=gap,
                        soft_warning=soft,
                        price_vs_median_pct=vs_median,
                        message=message,
                    )
                }
            )
        )
    return out
