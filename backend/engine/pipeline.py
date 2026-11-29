"""Run the whole engine over one business's raw inputs."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any

from app.schemas import (
    Baseline,
    BusinessSummary,
    Calibration,
    Certificate,
    ControlChart,
    Financing,
    Flag,
    Generator,
    Purchase,
    Rung,
    RungKey,
    Totals,
    Week,
)

from engine.calibration import compute_calibration
from engine.cusum import H, K, estimate_sigma, extract_flags, run_cusum
from engine.finance import financing as compute_financing
from engine.fuel_curve import build_generator
from engine.inputs import BusinessInputs
from engine.ladder import build_ladder, rung_fuel_control, rung_right_size, rung_solar_daytime
from engine.price_check import check_all, effective_litres
from engine.summary import build_summary, business_state
from engine.weather import TEMP_LABEL, peak_sun_hours, weekly_temps
from engine.weeks import build_weeks

CLEAN_WEEKS = 6  # sigma comes from the first ok weeks after each baseline


@dataclass
class LadderOverrides:
    right_size_capex: float | None = None
    solar_capex: float | None = None
    solar_cost_per_kwp: float | None = None


@dataclass
class Analysis:
    inputs: BusinessInputs
    summary: BusinessSummary
    generator: Generator
    calibration: Calibration | None
    baseline: Baseline | None
    weeks: list[Week]
    flags: list[Flag]
    purchases: list[Purchase]
    ladder: list[Rung]
    totals: Totals
    psh: float | None
    notes: list[str] = field(default_factory=list)

    def chart(self) -> ControlChart:
        if self.calibration is None or self.baseline is None:
            raise ValueError("No calibration yet")
        return ControlChart(
            business=self.summary,
            generator=self.generator,
            calibration=self.calibration,
            baseline=self.baseline,
            weeks=self.weeks,
            flags=self.flags,
            totals=self.totals,
            price_per_litre=self.inputs.price_per_litre,
        )

    def financing(
        self,
        min_ratio: float = 1.3,
        rate: float = 24.0,
        tenor: int = 24,
        rung: RungKey | None = None,
        quote: float | None = None,
    ) -> Financing:
        return compute_financing(
            self.generator, self.calibration, self.weeks, self.flags, self.ladder,
            self.purchases, self.inputs.price_per_litre,
            min_ratio=min_ratio, rate=rate, tenor=tenor, rung=rung, quote=quote,
        )


def series_dates(inputs: BusinessInputs) -> tuple[date | None, int]:
    """(start_date, n_weeks). Start is the stored date, or the day after the first
    hour-meter reading; the series runs to the week of the latest reading or purchase."""
    start = inputs.start_date
    if start is None and inputs.readings:
        start = min(r.date for r in inputs.readings) + timedelta(days=1)
    if start is None:
        return None, 0
    dates = [r.date for r in inputs.readings] + [p.date for p in inputs.purchases]
    last = max([d for d in dates if d >= start], default=start)
    return start, max(1, math.ceil(((last - start).days + 1) / 7))


def analyse(
    inputs: BusinessInputs,
    power: dict[str, Any] | None = None,
    overrides: LadderOverrides | None = None,
) -> Analysis:
    """Weeks, CUSUM per baseline segment, flags, ladder and summary from raw inputs."""
    overrides = overrides or LadderOverrides()
    g = inputs.generator
    gen = build_generator(g.kva, g.power_factor, g.fuel_type, g.f0, g.f1)
    purchases = check_all(inputs.purchases)
    start, n_weeks = series_dates(inputs)
    temps = weekly_temps(power, start, n_weeks) if power and start else None
    weeks = (
        build_weeks(purchases, inputs.readings, start, n_weeks, temps, gen=gen)
        if start
        else []
    )

    notes: list[str] = []
    runs = sorted(inputs.calibrations, key=lambda c: c.effective_from or date.min)
    calibration: Calibration | None = None
    baseline: Baseline | None = None
    flags: list[Flag] = []
    out_weeks: list[Week] = [] if runs else weeks
    for i, run in enumerate(runs):
        lo = run.effective_from or date.min
        hi = runs[i + 1].effective_from if i + 1 < len(runs) else None
        seg = [w for w in weeks if w.start_date >= lo and (hi is None or w.start_date < hi)]
        calibration = compute_calibration(run.hours_start, run.hours_end, run.litres_refilled, gen)
        i0 = calibration.baseline_lph
        clean = [w.intensity for w in seg if w.status == "ok" and w.intensity is not None]
        sigma = estimate_sigma(clean[:CLEAN_WEEKS], i0)
        seg = run_cusum(seg, i0, sigma, K, H)
        flags += extract_flags(
            seg, i0, inputs.price_per_litre, purchases, inputs.equipment, inputs.sector
        )
        out_weeks += seg
        baseline = Baseline(lph=i0, sigma=sigma, k=K, h=H)
        if run.effective_from is not None:
            notes.append(
                f"Re-baselined from {run.effective_from.isoformat()}"
                + (f": {run.note}" if run.note else "")
                + f" ({i0:.2f} L/h)."
            )
    weeks = out_weeks

    psh = peak_sun_hours(power) if power else None
    ok_hours = [w.hours for w in weeks if w.status == "ok"]
    ladder: list[Rung] = []
    if calibration is not None and baseline is not None and ok_hours:
        hours_week = mean(ok_hours)
        price = inputs.price_per_litre
        ladder = build_ladder([
            rung_fuel_control(flags, weeks, price),
            rung_right_size(
                gen, calibration.implied_load_kw, hours_week, price, inputs.sector,
                capex=overrides.right_size_capex,
            ),
            rung_solar_daytime(
                calibration.implied_load_kw, inputs.daytime_hours_per_day, psh, baseline.lph,
                price, inputs.days_per_week, hours_week,
                cost_per_kwp=overrides.solar_cost_per_kwp, capex=overrides.solar_capex,
            ),
        ])

    state, headline = business_state(calibration is not None, weeks, flags, ladder, g.kva)
    summary = build_summary(
        inputs.id, inputs.name, inputs.city, inputs.sector, inputs.is_synthetic, g.kva,
        state, headline,
    )
    if weeks:
        lo_d, hi_d = weeks[0].start_date, weeks[-1].start_date + timedelta(days=7)
        in_range = [p for p in purchases if lo_d <= p.date < hi_d]
    else:
        in_range = []
    totals = Totals(
        litres_bought=sum(effective_litres(p) or 0.0 for p in in_range),
        naira_spent=sum(
            (p.bank_amount if p.bank_amount is not None else p.amount_paid) or 0.0
            for p in in_range
        ),
        weeks=len(weeks),
    )
    if temps is not None:
        notes.append(TEMP_LABEL)
    return Analysis(
        inputs=inputs, summary=summary, generator=gen, calibration=calibration,
        baseline=baseline, weeks=weeks, flags=flags, purchases=purchases, ladder=ladder,
        totals=totals, psh=psh, notes=notes,
    )


METHOD_NOTES = [
    "Fuel curve: HOMER linear model F = F0·Y + F1·P with F0 = 0.033 and F1 = 0.273 L/h per kW; "
    "the site's own calibration run sets the baseline and the curve only checks it is plausible.",
    "Drift detection: one-sided CUSUM on weekly litres per hour, k = 0.5, h = 4, sigma from the "
    "first clean weeks with a floor of 5% of the baseline. The flag starts the week after CUSUM "
    "was last zero.",
    "Unaccounted litres = sum of (weekly intensity − baseline) × hours over the flagged run.",
    "Price check: a receipt is flagged when its amount differs from the matched bank alert by "
    "more than 2%; its litres are then counted as bank amount ÷ unit price.",
    "Verified spend counts bank-matched purchases and cash receipts only, capped at what the "
    "generator can burn at full load.",
    "CO₂: 2.68 kg per litre of diesel. Monthly figures are weekly × 4.33.",
    "Possible causes always start with higher business load or seasonal heat. A flag is a pattern "
    "to review with the people involved, not a finding about anyone.",
]


def certificate(
    a: Analysis, fin: Financing, generated_at: datetime, round_json: Any
) -> Certificate:
    """Certificate with an ID derived from the rounded content, so it is stable."""
    chart = a.chart()
    content = round_json(
        {
            "chart": chart.model_dump(mode="json"),
            "financing": fin.model_dump(mode="json"),
            "ladder": [r.model_dump(mode="json") for r in a.ladder],
        }
    )
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:8].upper()
    notes = list(METHOD_NOTES) + a.notes
    if a.summary.is_synthetic:
        notes.append("Synthetic demo data: the business and its records are invented.")
    return Certificate(
        business=a.summary,
        generator=a.generator,
        calibration=chart.calibration,
        weeks=a.weeks,
        flags=a.flags,
        financing=fin,
        ladder=a.ladder,
        method_notes=notes,
        generated_at=generated_at,
        certificate_id=f"WS-{generated_at:%Y%m%d}-{digest}",
    )
