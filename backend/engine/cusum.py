"""One-sided CUSUM on weekly intensity, and flags extracted from it."""

from __future__ import annotations

import statistics
from datetime import timedelta

from app.schemas import EquipmentInput, Flag, LoadCheck, Purchase, Week

from engine.constants import CO2_KG_PER_LITRE
from engine.load_check import load_check
from engine.price_check import hard_check

K = 0.5
H = 4.0
SIGMA_FLOOR_FRAC = 0.05


def estimate_sigma(intensities: list[float], i0: float, floor_frac: float = SIGMA_FLOOR_FRAC) -> float:
    """Sample standard deviation of clean-week intensities, floored at floor_frac * i0."""
    sd = statistics.stdev(intensities) if len(intensities) >= 2 else 0.0
    return max(sd, floor_frac * i0)


def run_cusum(
    weeks: list[Week], i0: float, sigma: float, k: float = K, h: float = H
) -> list[Week]:
    """S_w = max(0, S_{w-1} + (I_w - i0) / sigma - k); flagged when S_w > h.

    Weeks that are not ok carry S forward unchanged and are never flagged.
    """
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    s = 0.0
    out: list[Week] = []
    for w in weeks:
        if w.status == "ok" and w.intensity is not None:
            s = max(0.0, s + (w.intensity - i0) / sigma - k)
            flagged = s > h
        else:
            flagged = False
        out.append(w.model_copy(update={"cusum": s, "flagged": flagged}))
    return out


def _excess(weeks: list[Week], i0: float) -> float:
    return sum(
        (w.intensity - i0) * w.hours
        for w in weeks
        if w.status == "ok" and w.intensity is not None
    )


def extract_flags(
    weeks: list[Week],
    i0: float,
    price: float,
    purchases: list[Purchase],
    equipment: list[EquipmentInput],
    sector: str,
) -> list[Flag]:
    """One flag per run of flagged weeks (weeks must come from run_cusum).

    - detected_week: first flagged week of the run.
    - start_week: the week after the last week with cusum == 0 before detection
      (week 1 if there is none).
    - litres: sum((I - i0) * H) from start_week to the last flagged week of the run;
      litres_at_detection: the same sum from start_week to detected_week.
    - purchase_ids: purchases dated in the window, hard-flagged ones first.
    """
    by_num = {w.week: w for w in weeks}
    flags: list[Flag] = []
    i = 0
    while i < len(weeks):
        if not weeks[i].flagged:
            i += 1
            continue
        detected = weeks[i]
        j = i
        while j + 1 < len(weeks) and (weeks[j + 1].flagged or weeks[j + 1].status != "ok"):
            j += 1
        while not weeks[j].flagged:  # trim trailing non-ok weeks
            j -= 1
        last = weeks[j]

        zeros = [w.week for w in weeks[:i] if w.cusum == 0.0]
        start = zeros[-1] + 1 if zeros else weeks[0].week

        window = [by_num[n] for n in range(start, last.week + 1) if n in by_num]
        to_detect = [w for w in window if w.week <= detected.week]
        baseline = [w for w in weeks if w.week < start and w.status == "ok"]

        litres = _excess(window, i0)
        litres_det = _excess(to_detect, i0)
        lc = load_check(window, baseline, equipment, sector)

        lo = window[0].start_date
        hi = window[-1].start_date + timedelta(days=7)
        in_window = sorted(
            (p for p in purchases if lo <= p.date < hi), key=lambda p: p.date
        )
        hard = [p.id for p in in_window if hard_check(p.litres, p.unit_price, p.bank_amount)[0]]
        rest = [p.id for p in in_window if p.id not in hard]

        flags.append(
            Flag(
                start_week=start,
                detected_week=detected.week,
                litres=litres,
                naira=litres * price,
                co2_kg=litres * CO2_KG_PER_LITRE,
                litres_at_detection=litres_det,
                naira_at_detection=litres_det * price,
                load_check=LoadCheck(
                    temp_anomaly_c=lc["temp_anomaly_c"],
                    equipment_changes=lc["equipment_changes"],
                    explained_by_load=lc["explained_by_load"],
                ),
                causes=lc["causes"],
                purchase_ids=hard + rest,
            )
        )
        i = j + 1
    return flags


def flag_window(flag: Flag, weeks: list[Week]) -> list[Week]:
    """Ok weeks from flag.start_week to the last week of its flagged run."""
    by_num = {w.week: w for w in weeks}
    last = flag.detected_week
    n = last + 1
    while n in by_num and (by_num[n].flagged or by_num[n].status != "ok"):
        if by_num[n].flagged:
            last = n
        n += 1
    return [
        by_num[n]
        for n in range(flag.start_week, last + 1)
        if n in by_num and by_num[n].status == "ok"
    ]


def active_flag(flags: list[Flag], weeks: list[Week]) -> Flag | None:
    """The flag whose run includes the latest ok week, if any."""
    ok = [w for w in weeks if w.status == "ok"]
    if not flags or not ok or not ok[-1].flagged:
        return None
    latest = ok[-1].week
    for f in reversed(flags):
        if any(w.week == latest for w in flag_window(f, weeks)):
            return f
    return None
