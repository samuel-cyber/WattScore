"""Financing readiness: verified spend, saving, and what the saving can carry."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import TypedDict

from app.schemas import Calibration, Financing, Flag, Generator, Purchase, RungKey, Rung, Week

from engine.constants import WEEKS_PER_MONTH
from engine.cusum import active_flag
from engine.ladder import SOLAR_TENOR_SOURCE, default_tenor

MIN_OK_WEEKS = 4
LENDER_TERMS_NOTE = "Illustrative lender terms; the lender sets these"


def _naira(x: float) -> str:
    return f"₦{round(x):,}"


def annuity_payment(principal: float, annual_rate_pct: float, months: int) -> float:
    """Level monthly payment that repays `principal` over `months`."""
    if months <= 0:
        raise ValueError("Tenor must be at least one month.")
    r = annual_rate_pct / 100 / 12
    if r == 0:
        return principal / months
    return principal * r / (1 - (1 + r) ** -months)


def max_principal(payment: float, annual_rate_pct: float, months: int) -> float:
    """Largest principal a level monthly `payment` repays over `months`."""
    if months <= 0:
        raise ValueError("Tenor must be at least one month.")
    r = annual_rate_pct / 100 / 12
    if r == 0:
        return payment * months
    return payment * (1 - (1 + r) ** -months) / r


class VerifiedSpend(TypedDict):
    bank_verified: float
    receipted_cash: float
    physics_cap_monthly: float
    capped: bool
    verified_monthly_spend: float


def verified_monthly_spend(
    purchases: list[Purchase], weeks: list[Week], gen: Generator, price: float
) -> VerifiedSpend:
    """Monthly bank-verified naira + receipted cash, capped at what the generator can burn.

    - bank_verified: any purchase with a matched bank/POS alert, at the bank amount.
    - receipted_cash: receipts without a bank alert, at the receipt amount.
      Ledger and manual entries without a bank alert are not counted as verified.
    - physics cap: full-load L/h x average weekly hours (ok weeks) x 4.33 x price.
    """
    zero: VerifiedSpend = {
        "bank_verified": 0.0,
        "receipted_cash": 0.0,
        "physics_cap_monthly": 0.0,
        "capped": False,
        "verified_monthly_spend": 0.0,
    }
    if not weeks:
        return zero
    lo = weeks[0].start_date
    hi = weeks[-1].start_date + timedelta(days=7)
    bank = cash = 0.0
    for p in purchases:
        if not (lo <= p.date < hi):
            continue
        if p.bank_amount is not None:
            bank += p.bank_amount
        elif p.source == "receipt":
            amount = p.amount_paid
            if amount is None and p.litres is not None and p.unit_price is not None:
                amount = p.litres * p.unit_price
            cash += amount or 0.0
    per_month = WEEKS_PER_MONTH / len(weeks)
    bank_m, cash_m = bank * per_month, cash * per_month

    ok_hours = [w.hours for w in weeks if w.status == "ok"]
    if not ok_hours:
        return {**zero, "bank_verified": bank_m, "receipted_cash": cash_m,
                "verified_monthly_spend": bank_m + cash_m}
    cap = gen.full_load_lph * (sum(ok_hours) / len(ok_hours)) * WEEKS_PER_MONTH * price
    claimed = bank_m + cash_m
    return {
        "bank_verified": bank_m,
        "receipted_cash": cash_m,
        "physics_cap_monthly": cap,
        "capped": claimed > cap,
        "verified_monthly_spend": min(claimed, cap),
    }


def tenor_needed(principal: float, annual_rate_pct: float, payment: float) -> int | None:
    """Fewest months over which `payment` repays `principal`, or None if it never does."""
    if payment <= 0:
        return None
    r = annual_rate_pct / 100 / 12
    if r == 0:
        return math.ceil(principal / payment)
    if payment <= r * principal:
        return None
    return math.ceil(-math.log(1 - r * principal / payment) / math.log(1 + r))


def coverage_ratio(saving: float, principal: float, rate: float, tenor: int) -> float:
    return saving / annuity_payment(principal, rate, tenor)


def default_rung(ladder: list[Rung], rate: float, tenor: int | None = None) -> RungKey:
    """Among rungs with a cost and a saving, the one with the highest coverage ratio
    (each at its own default tenor unless a tenor is given); else right_size."""
    candidates = [
        r for r in sorted(ladder, key=lambda r: r.rank)
        if r.capex_naira and (r.naira_per_month or 0) > 0
    ]
    if not candidates:
        return "right_size"
    best = max(
        candidates,
        key=lambda r: coverage_ratio(
            r.naira_per_month or 0.0, r.capex_naira or 0.0, rate, tenor or default_tenor(r.key)
        ),
    )
    return best.key


def financing(
    gen: Generator,
    calibration: Calibration | None,
    weeks: list[Week],
    flags: list[Flag],
    ladder: list[Rung],
    purchases: list[Purchase],
    price: float,
    min_ratio: float = 1.3,
    rate: float = 24.0,
    tenor: int | None = None,
    rung: RungKey | None = None,
    quote: float | None = None,
) -> Financing:
    """Readiness verdict plus the largest payment and principal the saving can carry.

    - not_enough_data: no calibration, or fewer than 4 ok weeks.
    - fix_waste_first: a flag is active and not explained by load.
    - ready: otherwise.
    Max affordable payment = projected saving / min_ratio. Coverage at a quote =
    saving / annuity payment on the quote (the chosen rung's capex if no quote is given).
    Without a rung, the rung with the highest coverage is chosen. Without a tenor, the
    rung's default applies (solar 60 months, right-size 24).
    """
    if min_ratio <= 0:
        raise ValueError("The minimum coverage ratio must be above zero.")
    spend = verified_monthly_spend(purchases, weeks, gen, price)
    chosen: RungKey = rung or default_rung(ladder, rate, tenor)
    tenor_defaulted = tenor is None
    tenor = tenor or default_tenor(chosen)
    chosen_rung = next((r for r in ladder if r.key == chosen), None)
    saving = (chosen_rung.naira_per_month or 0.0) if chosen_rung else 0.0
    payment = saving / min_ratio
    principal = max_principal(payment, rate, tenor)

    if quote is None and chosen_rung is not None and chosen_rung.capex_naira:
        quote = chosen_rung.capex_naira
    coverage = None
    if quote is not None and quote > 0:
        coverage = saving / annuity_payment(quote, rate, tenor)

    ok_weeks = sum(1 for w in weeks if w.status == "ok")
    flag = active_flag(flags, weeks)
    reasons: list[str] = []
    if calibration is None or ok_weeks < MIN_OK_WEEKS:
        readiness = "not_enough_data"
        if calibration is None:
            reasons.append("Add a calibration run so there is a measured baseline.")
        if ok_weeks < MIN_OK_WEEKS:
            reasons.append(
                f"Add at least {MIN_OK_WEEKS} weeks of purchases and hours "
                f"({ok_weeks} so far)."
            )
    elif flag is not None and not flag.load_check.explained_by_load:
        readiness = "fix_waste_first"
        reasons.append(
            f"Fuel use has drifted above baseline since week {flag.start_week}, "
            "and the load check does not explain it. Fix the waste before financing."
        )
    else:
        readiness = "ready"
        reasons.append(
            f"{ok_weeks} weeks of records with no unexplained drift give a measured baseline."
        )
        if saving > 0:
            reasons.append(
                f"The chosen fix saves about {_naira(saving)} a month, which can carry a payment "
                f"of up to {_naira(payment)}."
            )

    if spend["capped"]:
        reasons.append(
            "Claimed diesel spend is more than this generator can physically burn, "
            "so verified spend is capped at the physical limit."
        )
    if coverage is not None and quote is not None and coverage < min_ratio:
        need = tenor_needed(quote, rate, payment)
        at_most = f"a cost of at most {_naira(principal)} over {tenor} months"
        if need is not None and need <= 360:
            fix = f"It would qualify with a tenor of about {need} months at {rate:g}%, or {at_most}."
        else:
            fix = f"No tenor works at {rate:g}%; it would qualify at {at_most}."
        reasons.append(
            f"At {_naira(quote)} the saving covers the payment {coverage:.2f} times, below the "
            f"lender's minimum of {min_ratio:g}. {fix}"
        )
    if tenor_defaulted and chosen == "solar_daytime":
        reasons.append(f"{tenor}-month tenor: {SOLAR_TENOR_SOURCE}")
    reasons.append(LENDER_TERMS_NOTE)

    return Financing(
        verified_monthly_spend=spend["verified_monthly_spend"],
        bank_verified=spend["bank_verified"],
        receipted_cash=spend["receipted_cash"],
        physics_cap_monthly=spend["physics_cap_monthly"],
        capped=spend["capped"],
        chosen_rung=chosen,
        projected_monthly_saving=saving,
        min_coverage_ratio=min_ratio,
        annual_rate_pct=rate,
        tenor_months=tenor,
        max_affordable_payment=payment,
        max_principal=principal,
        coverage_ratio_at_quote=coverage,
        readiness=readiness,
        reasons=reasons,
    )
