"""One-line headline and overall state for a business."""

from __future__ import annotations

from typing import Literal

from app.schemas import BusinessSummary, Flag, Rung, Week

from engine.cusum import active_flag, flag_window

MIN_OK_WEEKS = 4
OVERSIZED_RATIO = 0.5  # right-size target at most half the current size


def _naira(x: float) -> str:
    return f"₦{round(x):,}"


def business_state(
    has_calibration: bool, weeks: list[Week], flags: list[Flag], ladder: list[Rung], kva: float
) -> tuple[Literal["drift", "clean", "oversized", "new"], str]:
    """(state, headline).

    - new: no calibration or fewer than 4 ok weeks.
    - drift: an active flag not explained by load.
    - oversized: the right-size rung targets at most half the current kVA.
    - clean: otherwise.
    """
    ok = sum(1 for w in weeks if w.status == "ok")
    if not has_calibration:
        return "new", "Add a calibration run to set the baseline"
    if ok < MIN_OK_WEEKS:
        return "new", f"Add at least {MIN_OK_WEEKS} weeks of purchases and hours ({ok} so far)"

    flag = active_flag(flags, weeks)
    if flag is not None and not flag.load_check.explained_by_load:
        return "drift", f"{_naira(flag.naira)} unaccounted since week {flag.start_week}"

    rs = next((r for r in ladder if r.key == "right_size"), None)
    if rs is not None:
        to_kva = rs.detail.get("to_kva")
        per_week = rs.detail.get("litres_per_week")
        if (
            isinstance(to_kva, (int, float))
            and isinstance(per_week, (int, float))
            and to_kva <= kva * OVERSIZED_RATIO
        ):
            return "oversized", (
                f"{per_week:.0f} L a week burned keeping a {kva:g} kVA engine turning"
            )

    past = [f for f in flags if not f.load_check.explained_by_load]
    if past:
        f = past[-1]
        window = flag_window(f, weeks)
        end = window[-1].week if window else f.detected_week
        return "clean", (
            f"No active drift; {_naira(f.naira)} unaccounted in weeks {f.start_week}–{end}"
        )
    return "clean", "No anomaly found"


def build_summary(
    business_id: str,
    name: str,
    city: str,
    sector: str,
    is_synthetic: bool,
    kva: float,
    state: Literal["drift", "clean", "oversized", "new"],
    headline: str,
) -> BusinessSummary:
    return BusinessSummary(
        id=business_id, name=name, city=city, sector=sector, is_synthetic=is_synthetic,
        generator_kva=kva, headline=headline, state=state,
    )
