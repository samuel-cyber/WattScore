"""HOMER linear fuel curve: F = f0 * Y + f1 * P (L/h), Y = rated kW, P = output kW."""

from __future__ import annotations

from typing import Literal

from app.schemas import FuelType, Generator


def rated_kw(kva: float, pf: float = 0.8) -> float:
    """Rated electrical output in kW."""
    return kva * pf


def fuel_rate(load_kw: float, rated_kw: float, f0: float, f1: float) -> float:
    """Fuel burn in L/h at a given load."""
    return f0 * rated_kw + f1 * load_kw


def full_load_rate(rated_kw: float, f0: float, f1: float) -> float:
    """Fuel burn in L/h at 100% load."""
    return fuel_rate(rated_kw, rated_kw, f0, f1)


def no_load_rate(rated_kw: float, f0: float) -> float:
    """Fuel burn in L/h idling at 0% load."""
    return f0 * rated_kw


def implied_load_kw(lph: float, rated_kw: float, f0: float, f1: float) -> float:
    """Average load implied by a burn rate, clipped to [0, rated_kw]."""
    load = (lph - no_load_rate(rated_kw, f0)) / f1
    return min(max(load, 0.0), rated_kw)


def plausible_range(
    rated_kw: float, f0: float, f1: float, margin: float = 0.25
) -> tuple[float, float]:
    """(low, high) L/h: no-load and full-load burn, each widened by `margin` for engine age."""
    return (
        no_load_rate(rated_kw, f0) * (1 - margin),
        full_load_rate(rated_kw, f0, f1) * (1 + margin),
    )


def plausibility(
    lph: float, rated_kw: float, f0: float, f1: float, margin: float = 0.25
) -> Literal["below", "inside", "above"]:
    """Whether a measured burn rate is physically plausible for this generator."""
    low, high = plausible_range(rated_kw, f0, f1, margin)
    if lph < low:
        return "below"
    if lph > high:
        return "above"
    return "inside"


def build_generator(
    kva: float,
    pf: float = 0.8,
    fuel_type: FuelType = "diesel",
    f0: float = 0.033,
    f1: float = 0.273,
) -> Generator:
    """Generator record with derived rated kW and full/no-load burn."""
    kw = rated_kw(kva, pf)
    return Generator(
        kva=kva,
        rated_kw=kw,
        power_factor=pf,
        fuel_type=fuel_type,
        f0=f0,
        f1=f1,
        full_load_lph=full_load_rate(kw, f0, f1),
        no_load_lph=no_load_rate(kw, f0),
    )
