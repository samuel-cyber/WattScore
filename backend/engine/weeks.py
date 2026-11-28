"""Weekly litres, hours, intensity and status from purchases and hour-meter readings."""

from __future__ import annotations

from datetime import date, timedelta

from app.schemas import Generator, Purchase, ReadingInput, Week

from engine.price_check import effective_litres
from engine.tank import horizontal_cylinder_litres

INPUT_ERROR_FACTOR = 1.05
MAX_HOURS_PER_WEEK = 168.0


def week_index(d: date, start_date: date) -> int:
    """1-based week number of a date relative to `start_date` (week 1 starts on start_date)."""
    return (d - start_date).days // 7 + 1


def _closing_reading(readings: list[ReadingInput], end: date) -> ReadingInput | None:
    """Latest reading dated before `end` (readings must be sorted by date)."""
    before = [r for r in readings if r.date < end]
    return before[-1] if before else None


def with_rolling4(weeks: list[Week]) -> list[Week]:
    """Fill rolling4 = sum(litres, 4 wks) / sum(hours, 4 wks).

    Null for the first three weeks and whenever any of the four weeks is not `ok`.
    """
    out: list[Week] = []
    for i, w in enumerate(weeks):
        window = weeks[i - 3 : i + 1] if i >= 3 else []
        roll = None
        if window and all(x.status == "ok" for x in window):
            hours = sum(x.hours for x in window)
            roll = sum(x.litres for x in window) / hours if hours > 0 else None
        out.append(w.model_copy(update={"rolling4": roll}))
    return out


def build_weeks(
    purchases: list[Purchase],
    readings: list[ReadingInput],
    start_date: date,
    n_weeks: int,
    temps: list[float | None] | None,
    *,
    gen: Generator,
    tank: tuple[float, float] | None = None,
) -> list[Week]:
    """Build the weekly series. Leaves cusum = 0 and flagged = False for run_cusum.

    - litres: sum of effective litres bought in the week, minus the rise in tank
      volume when both the opening and closing readings have a dip and `tank`
      (radius_cm, length_cm) is given.
    - hours: closing meter reading of the week minus the closing reading of the
      previous week (for week 1, the last reading before start_date). A missing
      reading on either side means status insufficient_data; hours are never estimated.
    - status input_error when hours are negative or over 168, or litres exceed the
      full-load rate x hours x 1.05.
    - intensity = litres / hours for ok weeks, else null.
    """
    readings = sorted(readings, key=lambda r: r.date)
    bought = [0.0] * n_weeks
    for p in purchases:
        w = week_index(p.date, start_date)
        litres = effective_litres(p)
        if 1 <= w <= n_weeks and litres is not None:
            bought[w - 1] += litres

    weeks: list[Week] = []
    for w in range(1, n_weeks + 1):
        ws = start_date + timedelta(weeks=w - 1)
        opening = _closing_reading(readings, ws)
        closing = _closing_reading(readings, ws + timedelta(days=7))
        if opening is not None and opening.date < ws - timedelta(days=7):
            opening = None  # previous week had no reading: delta would span two weeks
        if closing is not None and closing.date < ws:
            closing = None  # no reading in this week

        litres = bought[w - 1]
        hours = 0.0
        intensity = None
        if opening is None or closing is None:
            status = "insufficient_data"
        else:
            hours = closing.hours - opening.hours
            if tank is not None and opening.dip_cm is not None and closing.dip_cm is not None:
                v_open = horizontal_cylinder_litres(opening.dip_cm, *tank)
                v_close = horizontal_cylinder_litres(closing.dip_cm, *tank)
                litres -= v_close - v_open
            if hours <= 0 and litres <= 0:
                status = "insufficient_data"
            elif (
                hours <= 0
                or hours > MAX_HOURS_PER_WEEK
                or litres > gen.full_load_lph * hours * INPUT_ERROR_FACTOR
            ):
                status = "input_error"
            else:
                status = "ok"
                intensity = litres / hours

        weeks.append(
            Week(
                week=w,
                start_date=ws,
                litres=litres,
                hours=hours,
                intensity=intensity,
                rolling4=None,
                cusum=0.0,
                flagged=False,
                status=status,
                temp_c=temps[w - 1] if temps is not None else None,
            )
        )
    return with_rolling4(weeks)
