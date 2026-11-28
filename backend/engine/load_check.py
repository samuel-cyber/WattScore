"""Load check: can more load (new equipment or heat) explain a flag?"""

from __future__ import annotations

from datetime import timedelta
from statistics import mean
from typing import TypedDict

from app.schemas import EquipmentInput, Week

from engine.constants import CAUSES

TEMP_ANOMALY_C = 1.5
COOLING_KEYWORDS = ("cool", "cold", "refrigerat", "freez")


class LoadCheckResult(TypedDict):
    temp_anomaly_c: float | None
    equipment_changes: list[str]
    explained_by_load: bool
    causes: list[str]


def sector_has_cooling(sector: str) -> bool:
    s = sector.lower()
    return any(k in s for k in COOLING_KEYWORDS)


def _mean_temp(weeks: list[Week]) -> float | None:
    temps = [w.temp_c for w in weeks if w.temp_c is not None]
    return mean(temps) if temps else None


def load_check(
    window_weeks: list[Week],
    baseline_weeks: list[Week],
    equipment: list[EquipmentInput],
    sector: str,
) -> LoadCheckResult:
    """explained_by_load = equipment added in the window, or (cooling sector and the
    window is more than 1.5 °C warmer than the baseline). Causes always list load first."""
    t_win, t_base = _mean_temp(window_weeks), _mean_temp(baseline_weeks)
    anomaly = t_win - t_base if t_win is not None and t_base is not None else None

    changes: list[str] = []
    if window_weeks:
        lo = window_weeks[0].start_date
        hi = window_weeks[-1].start_date + timedelta(days=7)
        changes = [e.description for e in equipment if lo <= e.date < hi]

    hot = anomaly is not None and anomaly > TEMP_ANOMALY_C and sector_has_cooling(sector)
    return {
        "temp_anomaly_c": anomaly,
        "equipment_changes": changes,
        "explained_by_load": bool(changes) or hot,
        "causes": list(CAUSES),
    }
