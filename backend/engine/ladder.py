"""Fix ladder: fuel control, right-sizing and daytime solar, ranked by payback."""

from __future__ import annotations

from app.schemas import Flag, Generator, Rung, Week

from engine.constants import CO2_KG_PER_LITRE, WEEKS_PER_MONTH
from engine.cusum import active_flag, flag_window
from engine.fuel_curve import fuel_rate, rated_kw
from engine.load_check import sector_has_cooling

KVA_SIZES = [10, 15, 20, 25, 30, 40, 50, 60, 80, 100]
HEADROOM_COOLING = 2.0
HEADROOM_DEFAULT = 1.25
PERFORMANCE_RATIO = 0.75
KEY_ORDER = ["fuel_control", "right_size", "solar_daytime"]
_EPS = 1e-9


def _naira(x: float) -> str:
    return f"₦{round(x):,}"


def _monthly(litres_week: float, price: float) -> tuple[float, float, float]:
    """(litres, naira, co2_kg) per month from litres per week."""
    litres = litres_week * WEEKS_PER_MONTH
    return litres, litres * price, litres * CO2_KG_PER_LITRE


def _payback(capex: float | None, naira_per_month: float) -> float | None:
    if capex is None or naira_per_month <= 0:
        return None
    return capex / naira_per_month


def headroom_for(sector: str) -> float:
    return HEADROOM_COOLING if sector_has_cooling(sector) else HEADROOM_DEFAULT


def right_size_kva(load_kw: float, pf: float, headroom: float) -> int | None:
    """Smallest standard size covering load x headroom, or None if above the range."""
    need = load_kw * headroom / pf
    for size in KVA_SIZES:
        if size >= need - _EPS * max(need, 1.0):
            return size
    return None


def rung_fuel_control(flags: list[Flag], weeks: list[Week], price: float) -> Rung:
    """Saving = unaccounted litres per week x price, if an unexplained flag is active."""
    flag = active_flag(flags, weeks)
    if flag is not None and not flag.load_check.explained_by_load:
        window = flag_window(flag, weeks)
        l_week = flag.litres / len(window)
        litres, naira, co2 = _monthly(l_week, price)
        return Rung(
            rank=0,
            key="fuel_control",
            name="Weekly fuel-control routine",
            summary="Log every delivery and the hour meter each week, and match receipts to bank alerts.",
            capex_naira=0,
            naira_per_month=naira,
            litres_per_month=litres,
            co2_kg_per_month=co2,
            payback_months=0,
            detail={
                "excess_litres_per_week": l_week,
                "flag_start_week": flag.start_week,
                "flag_weeks": len(window),
            },
            assumptions=[
                "Assumes the flagged excess stops once the routine starts",
                f"Diesel at {_naira(price)} per litre",
            ],
            is_illustrative_cost=False,
        )
    reason = (
        "The active drift is explained by higher load, so no saving is claimed"
        if flag is not None
        else "No active drift, so no saving is claimed"
    )
    return Rung(
        rank=0,
        key="fuel_control",
        name="Weekly fuel-control routine",
        summary="No unexplained drift right now. Keep logging deliveries and hours weekly to stay that way.",
        capex_naira=0,
        naira_per_month=0,
        litres_per_month=0,
        co2_kg_per_month=0,
        payback_months=None,
        detail={},
        assumptions=[reason],
        is_illustrative_cost=False,
    )


def rung_right_size(
    gen: Generator,
    load_kw: float,
    hours_week: float,
    price: float,
    sector: str,
    capex: float | None = None,
) -> Rung:
    """Saving = (F_old - F_new at the same load) x hours x price.

    Headroom is 2.0 for sectors with cooling (compressor start-up), else 1.25.
    """
    headroom = headroom_for(sector)
    to_kva = right_size_kva(load_kw, gen.power_factor, headroom)
    base_assumptions = [
        f"Same {load_kw:.1f} kW average load as the calibration run",
        f"Keeps {headroom:.2f}x headroom for start-up loads".replace(".00x", ".0x"),
        f"{hours_week:.0f} generator hours a week",
    ]
    if to_kva is None or to_kva >= gen.kva:
        return Rung(
            rank=0,
            key="right_size",
            name="Right-size the generator",
            summary="The generator is already about the right size for the measured load.",
            capex_naira=None,
            naira_per_month=0,
            litres_per_month=0,
            co2_kg_per_month=0,
            payback_months=None,
            detail={"from_kva": gen.kva, "to_kva": gen.kva, "load_kw": load_kw, "headroom": headroom},
            assumptions=base_assumptions,
            is_illustrative_cost=False,
        )
    f_old = fuel_rate(load_kw, gen.rated_kw, gen.f0, gen.f1)
    f_new = fuel_rate(load_kw, rated_kw(to_kva, gen.power_factor), gen.f0, gen.f1)
    l_week = (f_old - f_new) * hours_week
    litres, naira, co2 = _monthly(l_week, price)
    quote_note = (
        "Cost from the quote you entered"
        if capex is not None
        else "Enter a real quote for the smaller generator"
    )
    return Rung(
        rank=0,
        key="right_size",
        name="Right-size the generator",
        summary=f"Swap the {gen.kva:g} kVA generator for a {to_kva} kVA one sized to the measured load.",
        capex_naira=capex,
        naira_per_month=naira,
        litres_per_month=litres,
        co2_kg_per_month=co2,
        payback_months=_payback(capex, naira),
        detail={
            "from_kva": gen.kva,
            "to_kva": to_kva,
            "load_kw": load_kw,
            "headroom": headroom,
            "lph_before": f_old,
            "lph_after": f_new,
            "litres_per_week": l_week,
        },
        assumptions=[*base_assumptions, quote_note],
        is_illustrative_cost=False,
    )


def rung_solar_daytime(
    load_kw: float,
    day_hours_per_day: float,
    psh: float | None,
    i0: float,
    price: float,
    days_per_week: float = 7,
    hours_week: float | None = None,
    pr: float = PERFORMANCE_RATIO,
    cost_per_kwp: float | None = None,
    capex: float | None = None,
    illustrative_cost: bool = False,
) -> Rung:
    """Saving = daytime generator hours displaced x baseline intensity x price.

    kWp = daytime kWh per day / (peak sun hours x performance ratio).
    Capex = the quote if given, else kWp x cost_per_kwp if given, else null.
    """
    day_hours_week = day_hours_per_day * days_per_week
    if hours_week is not None:
        day_hours_week = min(day_hours_week, hours_week)
    l_week = day_hours_week * i0
    litres, naira, co2 = _monthly(l_week, price)
    kwp = load_kw * day_hours_per_day / (psh * pr) if psh else None
    if capex is None and cost_per_kwp is not None and kwp is not None:
        capex = kwp * cost_per_kwp
    else:
        illustrative_cost = False

    detail: dict[str, int | float | str] = {
        "daytime_hours_per_week": day_hours_week,
        "daytime_load_kw": load_kw,
        "baseline_lph": i0,
        "performance_ratio": pr,
    }
    if psh is not None:
        detail["peak_sun_hours"] = psh
    if kwp is not None:
        detail["kwp"] = kwp
    assumptions = [
        f"{day_hours_per_day:g} daytime generator hours a day, {days_per_week:g} days a week",
        f"Displaced fuel at the {i0:.2f} L/h baseline",
        f"Performance ratio {pr:g}",
    ]
    if psh is not None:
        assumptions.append(f"{psh:.2f} peak sun hours a day (NASA POWER, 2025 annual mean)")
    else:
        assumptions.append("System size waits for peak sun hours")
    if capex is None:
        assumptions.append("Enter an installer quote")
    elif illustrative_cost:
        assumptions.append("Illustrative cost, replace with a real quote")
    return Rung(
        rank=0,
        key="solar_daytime",
        name="Solar for daytime load",
        summary=(
            f"About {kwp:.1f} kWp of solar to cover daytime load, so the generator runs only outside sun hours."
            if kwp is not None
            else "Cover daytime load with solar so the generator runs only outside sun hours."
        ),
        capex_naira=capex,
        naira_per_month=naira,
        litres_per_month=litres,
        co2_kg_per_month=co2,
        payback_months=_payback(capex, naira),
        detail=detail,
        assumptions=assumptions,
        is_illustrative_cost=illustrative_cost,
    )


def build_ladder(rungs: list[Rung]) -> list[Rung]:
    """Rank by payback: capex 0 first, null payback last; ties keep the standard order."""

    def sort_key(r: Rung) -> tuple[bool, float, int]:
        return (r.payback_months is None, r.payback_months or 0.0, KEY_ORDER.index(r.key))

    ranked = sorted(rungs, key=sort_key)
    return [r.model_copy(update={"rank": i}) for i, r in enumerate(ranked, start=1)]
