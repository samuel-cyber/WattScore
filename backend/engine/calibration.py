"""Site calibration: litres refilled over metered hours gives the baseline L/h."""

from __future__ import annotations

from app.schemas import Calibration, Generator

from engine.fuel_curve import implied_load_kw, plausibility, plausible_range

MIN_RUN_HOURS = 2.0


def compute_calibration(
    hours_start: float, hours_end: float, litres: float, gen: Generator
) -> Calibration:
    """Baseline, implied load and plausibility from one calibration run.

    Raises ValueError if hours_end <= hours_start, the run is under 2 h, or litres <= 0.
    """
    if hours_end <= hours_start:
        raise ValueError("The end hour-meter reading must be after the start reading.")
    run = hours_end - hours_start
    if run < MIN_RUN_HOURS:
        raise ValueError(f"Run the generator for at least {MIN_RUN_HOURS:g} hours.")
    if litres <= 0:
        raise ValueError("Litres refilled must be more than zero.")

    lph = litres / run
    load = implied_load_kw(lph, gen.rated_kw, gen.f0, gen.f1)
    pct = 100 * load / gen.rated_kw
    verdict = plausibility(lph, gen.rated_kw, gen.f0, gen.f1)
    low, high = plausible_range(gen.rated_kw, gen.f0, gen.f1)
    kva = f"{gen.kva:g}"
    if verdict == "inside":
        message = (
            f"{lph:.1f} L/h is inside the expected range for a {kva} kVA generator "
            f"({low:.1f} to {high:.1f} L/h). It implies an average load of about "
            f"{load:.1f} kW ({pct:.0f}% of capacity)."
        )
    else:
        message = (
            f"{lph:.1f} L/h is {verdict} the expected range for a {kva} kVA generator "
            f"({low:.1f} to {high:.1f} L/h). Check the readings and repeat the calibration run."
        )
    return Calibration(
        hours_start=hours_start,
        hours_end=hours_end,
        litres_refilled=litres,
        baseline_lph=lph,
        implied_load_kw=load,
        implied_load_pct=pct,
        plausibility=verdict,
        message=message,
    )
