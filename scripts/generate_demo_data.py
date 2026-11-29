"""Generate the three synthetic demo businesses as raw inputs.

Writes backend/data/demo/{supermarket,print_press,cold_room}.json holding only raw
inputs (business, generator, calibration, purchases, weekly hour-meter readings,
equipment log). Weeks, flags, ladder and financing are built by the engine.

Every scenario's expected outcome is asserted. If one fails, change the seed, never
the detector:  python scripts/generate_demo_data.py --search  finds the next good seed.

Run from the repo root:  python scripts/generate_demo_data.py
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas import Purchase, PurchaseCheck, ReadingInput  # noqa: E402
from engine.inputs import BusinessInputs, CalibrationRun, GeneratorSpec  # noqa: E402
from engine.pipeline import Analysis, analyse  # noqa: E402
from engine.price_check import effective_litres  # noqa: E402

DEMO = ROOT / "backend" / "data" / "demo"
CACHE = ROOT / "backend" / "data" / "cache"
START = date(2026, 9, 7)
N_WEEKS = 12
PRICE = 1750.0
PRICE_NOISE = 0.02
BANK_SHARE = 0.7


@dataclass(frozen=True)
class Scenario:
    id: str
    name: str
    city: str
    sector: str
    kva: float
    i0: float
    cal_hours: float
    meter_start: float
    hours_mean: int
    hours_spread: int
    day_hours: float
    days_per_week: float
    noise: float
    shift_from_week: int | None = None
    shift: float = 1.0


SCENARIOS = {
    "supermarket": Scenario(
        "supermarket", "Bello Supermarket", "Surulere, Lagos", "retail with cooling",
        kva=40, i0=4.3, cal_hours=5, meter_start=1000, hours_mean=77, hours_spread=3,
        day_hours=8, days_per_week=7, noise=0.05, shift_from_week=7, shift=1.12,
    ),
    "print_press": Scenario(
        "print_press", "Adeyemi Print Press", "Ojota, Lagos", "printing",
        kva=20, i0=2.985, cal_hours=4, meter_start=3120, hours_mean=54, hours_spread=2,
        day_hours=9, days_per_week=6, noise=0.05,
    ),
    "cold_room": Scenario(
        "cold_room", "Okafor Cold Room", "Mile 12, Lagos", "cold storage",
        kva=60, i0=4.86, cal_hours=6, meter_start=8400, hours_mean=168, hours_spread=0,
        day_hours=10, days_per_week=7, noise=0.04,
    ),
}

# Chosen with --search: the first seed from 42 upwards that meets the expected outcome.
SEEDS = {"supermarket": 56, "print_press": 42, "cold_room": 42}
ID_PREFIX = {"supermarket": "sm", "print_press": "pp", "cold_room": "cr"}

# Supermarket week-8 receipt: claims 250 L at ₦1,750 (₦437,500); bank alert ₦358,750.
HARD_WEEK, HARD_LITRES, HARD_PRICE, HARD_BANK = 8, 250.0, 1750.0, 358_750.0

BLANK_CHECK = PurchaseCheck(
    hard_flag=False, hard_gap_pct=None, soft_warning=False, price_vs_median_pct=None, message=None
)


def _split(rng: random.Random, total: int, parts: int) -> list[int]:
    """Split a multiple of 5 into `parts` multiples of 5, each at least 20% of the total."""
    units = total // 5
    while True:
        cuts = sorted(rng.sample(range(1, units), parts - 1))
        sizes = [b - a for a, b in zip([0, *cuts], [*cuts, units])]
        if min(sizes) >= units * 0.2:
            return [s * 5 for s in sizes]


def generate(s: Scenario, seed: int) -> BusinessInputs:
    rng = random.Random(seed)
    prefix = ID_PREFIX[s.id]

    # Weekly hours and true intensity: I_w = I0 x shift x (1 + N(0, noise)).
    hours = [
        float(s.hours_mean + rng.randint(-s.hours_spread, s.hours_spread)) for _ in range(N_WEEKS)
    ]
    intensity = [
        s.i0
        * (s.shift if s.shift_from_week and w >= s.shift_from_week else 1.0)
        * (1 + rng.gauss(0, s.noise))
        for w in range(1, N_WEEKS + 1)
    ]

    # Deliveries: weekly litres rounded to 5 L, split into 2-3 deliveries.
    raw: list[tuple[int, int, float, float | None, bool]] = []  # week, slot, litres, price, hard
    for w in range(1, N_WEEKS + 1):
        total = int(5 * round(intensity[w - 1] * hours[w - 1] / 5))
        if s.id == "supermarket" and w == HARD_WEEK:
            raw.append((w, 0, HARD_LITRES, HARD_PRICE, True))
            rest = total - int(HARD_BANK / HARD_PRICE)
            for j, q in enumerate(_split(rng, rest, 2), start=1):
                raw.append((w, j, float(q), None, False))
        else:
            for j, q in enumerate(_split(rng, total, rng.choice([2, 3]))):
                raw.append((w, j, float(q), None, False))

    normal = sum(1 for r in raw if not r[4])
    n_bank = round(BANK_SHARE * normal)
    sources = ["bank_alert"] * n_bank + ["receipt"] * (normal - n_bank)
    rng.shuffle(sources)

    purchases: list[Purchase] = []
    for n, (w, j, q, price, hard) in enumerate(raw, start=1):
        day = START + timedelta(weeks=w - 1, days=min(6, j * 3 + rng.randint(0, 2)))
        if price is None:
            price = round(PRICE * (1 + rng.gauss(0, PRICE_NOISE)), -1)
        amount = q * price
        if hard:
            source, bank = "receipt", HARD_BANK
        else:
            source = sources.pop()
            bank = amount if source == "bank_alert" else None
        purchases.append(
            Purchase(
                id=f"{prefix}-p{n:03d}", date=day, litres=q, unit_price=price,
                amount_paid=amount, bank_amount=bank, source=source, confidence=None,
                confirmed=True, check=BLANK_CHECK, image_url=None,
            )
        )

    # Hour meter: calibration run, then a reading every Sunday evening.
    cal_end = s.meter_start + s.cal_hours
    meter = cal_end
    readings = [ReadingInput(date=START - timedelta(days=1), hours=meter)]
    for w in range(1, N_WEEKS + 1):
        meter += hours[w - 1]
        readings.append(ReadingInput(date=START + timedelta(weeks=w, days=-1), hours=meter))

    return BusinessInputs(
        id=s.id,
        name=s.name,
        city=s.city,
        sector=s.sector,
        is_synthetic=True,
        price_per_litre=PRICE,
        daytime_hours_per_day=s.day_hours,
        days_per_week=s.days_per_week,
        generator=GeneratorSpec(kva=s.kva),
        # Litres refilled = I0 x run hours, so the calibration reproduces I0 exactly.
        calibrations=[
            CalibrationRun(
                hours_start=s.meter_start, hours_end=cal_end,
                litres_refilled=round(s.i0 * s.cal_hours, 2),
            )
        ],
        start_date=START,
        purchases=purchases,
        readings=readings,
        equipment=[],
    )


def load_power(city: str) -> dict:
    from engine.weather import city_key

    return json.loads((CACHE / f"power_{city_key(city)}.json").read_text(encoding="utf-8"))


def problems(s: Scenario, a: Analysis) -> list[str]:
    """Expected outcome per scenario; an empty list means it passes."""
    out: list[str] = []
    if any(w.status != "ok" for w in a.weeks):
        out.append("not every week is ok")
    if s.id == "supermarket":
        if len(a.flags) != 1:
            out.append(f"{len(a.flags)} flags, expected 1")
        else:
            f = a.flags[0]
            if (f.start_week, f.detected_week) != (7, 9):
                out.append(f"flag start {f.start_week}, detected {f.detected_week}")
            if f.load_check.explained_by_load:
                out.append("flag explained by load")
        hard = [p for p in a.purchases if p.check.hard_flag]
        if len(hard) != 1 or effective_litres(hard[0]) != 205:
            out.append("week-8 receipt not hard-flagged at 205 L")
        if a.summary.state != "drift":
            out.append(f"state {a.summary.state}")
    elif s.id == "print_press":
        if a.flags:
            out.append(f"{len(a.flags)} flags, expected none")
        if a.summary.state != "clean":
            out.append(f"state {a.summary.state}")
    elif s.id == "cold_room":
        if a.flags:
            out.append(f"{len(a.flags)} flags, expected none")
        assert a.calibration is not None
        if abs(a.calibration.implied_load_pct - 25) > 0.5:
            out.append(f"implied load {a.calibration.implied_load_pct:.1f}%")
        rs = next(r for r in a.ladder if r.key == "right_size")
        if rs.detail.get("to_kva") != 30:
            out.append(f"right-size to {rs.detail.get('to_kva')} kVA")
        if abs(float(rs.detail.get("litres_per_week", 0)) - 133) > 1:
            out.append(f"right-size saves {rs.detail.get('litres_per_week')} L/week")
        if a.summary.state != "oversized":
            out.append(f"state {a.summary.state}")
    return out


def build(scenario: str, seed: int | None = None) -> tuple[BusinessInputs, Analysis]:
    s = SCENARIOS[scenario]
    inputs = generate(s, SEEDS[scenario] if seed is None else seed)
    return inputs, analyse(inputs, load_power(s.city))


def search(scenario: str, first: int = 42, tries: int = 500) -> int:
    for seed in range(first, first + tries):
        _, a = build(scenario, seed)
        if not problems(SCENARIOS[scenario], a):
            return seed
    raise RuntimeError(f"no seed found for {scenario}")


def main() -> None:
    if "--search" in sys.argv:
        for sc in SCENARIOS:
            print(f"{sc}: seed {search(sc)}")
        return
    DEMO.mkdir(parents=True, exist_ok=True)
    for sc, s in SCENARIOS.items():
        inputs, a = build(sc)
        bad = problems(s, a)
        assert not bad, f"{sc} (seed {SEEDS[sc]}): {bad}. Change the seed, never the detector."
        path = DEMO / f"{sc}.json"
        text = json.dumps(inputs.model_dump(mode="json"), indent=1, ensure_ascii=False)
        path.write_text(text + "\n", encoding="utf-8")
        print(f"{sc:12s} seed {SEEDS[sc]:4d}  {a.summary.state:9s} {a.summary.headline}")

    _, a = build("supermarket")
    f = a.flags[0]
    print("\nSupermarket flag")
    print(f"  start week        {f.start_week}")
    print(f"  detected week     {f.detected_week}")
    print(f"  litres            {f.litres:.1f} L (to detection {f.litres_at_detection:.1f} L)")
    print(f"  naira             ₦{round(f.naira):,} (to detection ₦{round(f.naira_at_detection):,})")
    print(f"  CO2               {f.co2_kg:.1f} kg")
    print(f"  temp anomaly      {f.load_check.temp_anomaly_c:.2f} °C (2025 NASA POWER)")


if __name__ == "__main__":
    main()
