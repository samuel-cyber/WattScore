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

# Illustrative solar costs (naira per kWp installed). Replace with a real quote.
SOLAR_COST_PER_KWP_DEFAULT = 1_400_000
SOLAR_COST_PER_KWP_LOW = 600_000
SOLAR_COST_PER_KWP_HIGH = 1_900_000
SOLAR_COST_SOURCE = (
    "MIMAH, Commercial Solar Installation Cost in Nigeria (2026), 10 kWp band: "
    "N1.4m-N1.9m per kWp"
)
SOLAR_COST_LOW_SOURCE = "Mars Solar Group, Diesel vs Solar Cost in Nigeria 2026, N600k-N900k per kW"

# Illustrative generator prices for a 30 kVA set; other sizes scale linearly by kVA.
GEN_PRICE_KVA = 30
GEN_PRICE_DEFAULT = 6_500_000
GEN_PRICE_LOW = 5_500_000
GEN_PRICE_HIGH = 8_500_000
GEN_PRICE_SOURCE = (
    "Titanium Power Solutions, Perkins 30kVA soundproof diesel generator listing, NGN 6,500,000"
)
GEN_PRICE_LOW_SOURCE = "Paykobo, Cummins 30 kVA listing"
GEN_PRICE_HIGH_SOURCE = "Zit Nigeria, Perkins UK 30kVA listing"

# Default loan tenors by rung (months). Illustrative; the lender sets these.
DEFAULT_TENOR_MONTHS = {"right_size": 24, "solar_daytime": 60}
FALLBACK_TENOR_MONTHS = 24
SOLAR_TENOR_SOURCE = "Lease-to-own solar in Nigeria runs 5-10 years, e.g. Arnergy (TechCrunch, Apr 2025)"


def default_tenor(key: str) -> int:
    return DEFAULT_TENOR_MONTHS.get(key, FALLBACK_TENOR_MONTHS)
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
    Capex is the quote if given, else an illustrative ₦6.5M for 30 kVA scaled by kVA.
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

    scale = to_kva / GEN_PRICE_KVA
    illustrative = capex is None
    if capex is not None:
        cost_notes = ["Cost from the quote you entered"]
    else:
        capex = GEN_PRICE_DEFAULT * scale
        cost_notes = [
            f"Illustrative cost {_naira(capex)} for a {to_kva} kVA set, replace with a real quote",
            f"Source: {GEN_PRICE_SOURCE}",
        ]
        if to_kva != GEN_PRICE_KVA:
            cost_notes.append(
                f"Scaled linearly by kVA from the {GEN_PRICE_KVA} kVA price ({_naira(GEN_PRICE_DEFAULT)})"
            )
    cost_notes.append("Resale value of the old generator is not counted")

    detail: dict[str, int | float | str] = {
        "from_kva": gen.kva,
        "to_kva": to_kva,
        "load_kw": load_kw,
        "headroom": headroom,
        "lph_before": f_old,
        "lph_after": f_new,
        "litres_per_week": l_week,
    }
    if naira > 0 and illustrative:  # the market range only stands in for a missing quote
        detail["payback_months_low"] = GEN_PRICE_LOW * scale / naira
        detail["payback_months_high"] = GEN_PRICE_HIGH * scale / naira
        cost_notes.append(
            f"Payback range at {_naira(GEN_PRICE_LOW * scale)} ({GEN_PRICE_LOW_SOURCE}) to "
            f"{_naira(GEN_PRICE_HIGH * scale)} ({GEN_PRICE_HIGH_SOURCE})"
            + (", scaled by kVA" if to_kva != GEN_PRICE_KVA else "")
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
        detail=detail,
        assumptions=[*base_assumptions, *cost_notes],
        is_illustrative_cost=illustrative,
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
) -> Rung:
    """Saving = daytime generator hours displaced x baseline intensity x price.

    kWp = daytime kWh per day / (peak sun hours x performance ratio).
    Capex, in order: the user's quote; kWp x the user's cost per kWp; else kWp x the
    illustrative default of ₦1,400,000 per kWp (is_illustrative_cost = true).
    detail carries a payback range at ₦600,000 and ₦1,900,000 per kWp.
    """
    day_hours_week = day_hours_per_day * days_per_week
    if hours_week is not None:
        day_hours_week = min(day_hours_week, hours_week)
    l_week = day_hours_week * i0
    litres, naira, co2 = _monthly(l_week, price)
    kwp = load_kw * day_hours_per_day / (psh * pr) if psh else None

    illustrative = False
    cost_note: list[str] = []
    if capex is not None:
        cost_note.append("Cost from the quote you entered")
    elif kwp is not None and cost_per_kwp is not None:
        capex = kwp * cost_per_kwp
        cost_note.append(f"Cost at your {_naira(cost_per_kwp)} per kWp")
    elif kwp is not None:
        capex = kwp * SOLAR_COST_PER_KWP_DEFAULT
        illustrative = True
        cost_note += [
            f"Illustrative cost at {_naira(SOLAR_COST_PER_KWP_DEFAULT)} per kWp, "
            "replace with a real quote",
            f"Source: {SOLAR_COST_SOURCE}",
        ]
    else:
        cost_note.append("Enter an installer quote")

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
        if naira > 0 and illustrative:  # the market range only stands in for a missing cost
            detail["payback_months_low"] = kwp * SOLAR_COST_PER_KWP_LOW / naira
            detail["payback_months_high"] = kwp * SOLAR_COST_PER_KWP_HIGH / naira
            cost_note.append(
                f"Payback range at {_naira(SOLAR_COST_PER_KWP_LOW)} to "
                f"{_naira(SOLAR_COST_PER_KWP_HIGH)} per kWp. Low end: {SOLAR_COST_LOW_SOURCE}; "
                f"high end: {SOLAR_COST_SOURCE}"
            )

    assumptions = [
        f"{day_hours_per_day:g} daytime generator hours a day, {days_per_week:g} days a week",
        f"Displaced fuel at the {i0:.2f} L/h baseline",
        f"Performance ratio {pr:g}",
        f"{psh:.2f} peak sun hours a day (NASA POWER, 2025 annual mean)"
        if psh is not None
        else "System size waits for peak sun hours",
        *cost_note,
        f"Financed over {default_tenor('solar_daytime')} months by default: {SOLAR_TENOR_SOURCE}",
    ]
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
        is_illustrative_cost=illustrative,
    )


def build_ladder(rungs: list[Rung]) -> list[Rung]:
    """Rank by payback: capex 0 first, null payback last; ties keep the standard order."""

    def sort_key(r: Rung) -> tuple[bool, bool, float, int]:
        return (
            r.capex_naira != 0,
            r.payback_months is None,
            r.payback_months or 0.0,
            KEY_ORDER.index(r.key),
        )

    ranked = sorted(rungs, key=sort_key)
    return [r.model_copy(update={"rank": i}) for i, r in enumerate(ranked, start=1)]
