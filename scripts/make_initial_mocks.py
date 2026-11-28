"""Build the first mocks/ for the supermarket scenario from fixed inputs.

This is a stand-in until the engine exists. Every derived number is computed here,
asserted, and validated against backend/app/schemas.py. Once the engine is ready,
scripts/dump_mocks.py replaces this file.

Run from the repo root:  python scripts/make_initial_mocks.py
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas import (  # noqa: E402
    BusinessSummary,
    ControlChart,
    Financing,
    Purchase,
    Rung,
)

MOCKS = ROOT / "mocks"
SEED = 42

# --- Fixed inputs ------------------------------------------------------------

KVA, PF, F0, F1 = 40, 0.8, 0.033, 0.273
CAL_START, CAL_END, CAL_LITRES = 1000.0, 1005.0, 21.5
START = date(2026, 9, 7)
N_WEEKS = 12
HOURS = [77.0] * N_WEEKS
INTENSITY = [4.28, 4.35, 4.22, 4.38, 4.31, 4.26, 4.79, 4.86, 4.80, 4.88, 4.83, 4.85]
I0 = 4.3
CLEAN_WEEKS = 6
K, H = 0.5, 4.0
PRICE = 1750.0
CO2_PER_L = 2.68
WEEKS_PER_MONTH = 4.33
SIGMA_FLOOR_FRAC = 0.05
PLAUS_MARGIN = 0.25

KVA_SIZES = [10, 15, 20, 25, 30, 40, 50, 60, 80, 100]
HEADROOM = 2.0  # retail with cooling
DAY_HOURS_PER_DAY = 8
DAYS_PER_WEEK = 7

MIN_RATIO, RATE_PCT, TENOR = 1.3, 24.0, 24

CAUSES = [
    "higher business load or seasonal heat",
    "fuel siphoned or short-delivered",
    "inflated receipts",
    "a fuel leak",
    "a worn or badly serviced engine",
    "adulterated diesel",
    "extra loads connected",
    "hour-meter problems",
]


def r1(x: float) -> float:
    return round(x, 1)


def r3(x: float) -> float:
    return round(x, 3)


def naira(x: float) -> int:
    return int(round(x))


def fmt_naira(x: float) -> str:
    return f"₦{naira(x):,}"


# --- Generator and calibration ----------------------------------------------

rated_kw = KVA * PF
no_load = F0 * rated_kw
full_load = (F0 + F1) * rated_kw
baseline_lph = CAL_LITRES / (CAL_END - CAL_START)
load_kw = min(max((baseline_lph - no_load) / F1, 0.0), rated_kw)
load_pct = 100 * load_kw / rated_kw
lo, hi = no_load * (1 - PLAUS_MARGIN), full_load * (1 + PLAUS_MARGIN)
plaus = "below" if baseline_lph < lo else "above" if baseline_lph > hi else "inside"
assert plaus == "inside"
assert abs(full_load - 9.79) < 0.01

generator = {
    "kva": KVA,
    "rated_kw": r3(rated_kw),
    "power_factor": PF,
    "fuel_type": "diesel",
    "f0": F0,
    "f1": F1,
    "full_load_lph": r3(full_load),
    "no_load_lph": r3(no_load),
}
calibration = {
    "hours_start": CAL_START,
    "hours_end": CAL_END,
    "litres_refilled": CAL_LITRES,
    "baseline_lph": r3(baseline_lph),
    "implied_load_kw": r1(load_kw),
    "implied_load_pct": r1(load_pct),
    "plausibility": plaus,
    "message": (
        f"{baseline_lph:.1f} L/h is inside the expected range for a {KVA} kVA generator "
        f"({lo:.1f} to {hi:.1f} L/h). It implies an average load of about "
        f"{load_kw:.1f} kW ({load_pct:.0f}% of capacity)."
    ),
}

# --- Weeks, CUSUM and flag ----------------------------------------------------

litres = [i * h for i, h in zip(INTENSITY, HOURS)]
sigma = max(statistics.stdev(INTENSITY[:CLEAN_WEEKS]), SIGMA_FLOOR_FRAC * I0)

cusum, s = [], 0.0
for i in INTENSITY:
    s = max(0.0, s + (i - I0) / sigma - K)
    cusum.append(s)
flagged = [c > H for c in cusum]

detected_week = flagged.index(True) + 1
last_zero = max(w for w in range(1, detected_week) if cusum[w - 1] == 0.0)
start_week = last_zero + 1
last_flagged = max(w for w in range(1, N_WEEKS + 1) if flagged[w - 1])
window = range(start_week, last_flagged + 1)
flag_litres = sum((INTENSITY[w - 1] - I0) * HOURS[w - 1] for w in window)
flag_naira = flag_litres * PRICE
flag_co2 = flag_litres * CO2_PER_L

assert start_week == 7, start_week
assert detected_week == 9, detected_week

weeks = []
for w in range(1, N_WEEKS + 1):
    if w >= 4:
        roll = sum(litres[w - 4 : w]) / sum(HOURS[w - 4 : w])
    else:
        roll = None
    weeks.append(
        {
            "week": w,
            "start_date": (START + timedelta(weeks=w - 1)).isoformat(),
            "litres": r1(litres[w - 1]),
            "hours": HOURS[w - 1],
            "intensity": r3(INTENSITY[w - 1]),
            "rolling4": None if roll is None else r3(roll),
            "cusum": r3(cusum[w - 1]),
            "flagged": flagged[w - 1],
            "status": "ok",
            "temp_c": None,
        }
    )

# --- Purchases ----------------------------------------------------------------

rng = random.Random(SEED)
HARD_WEEK = 8
HARD_LITRES, HARD_PRICE, HARD_BANK = 250.0, 1750.0, 358_750.0
hard_effective = HARD_BANK / HARD_PRICE
assert hard_effective == 205.0


def split(total: int, parts: int) -> list[int]:
    """Split a multiple of 5 into `parts` multiples of 5, each at least 20% of the total."""
    units = total // 5
    while True:
        cuts = sorted(rng.sample(range(1, units), parts - 1))
        sizes = [b - a for a, b in zip([0, *cuts], [*cuts, units])]
        if min(sizes) >= units * 0.2:
            return [s * 5 for s in sizes]


raw = []  # (week, litres_effective, unit_price, source, is_hard)
for w in range(1, N_WEEKS + 1):
    total = int(5 * round(litres[w - 1] / 5))
    if w == HARD_WEEK:
        rest = total - int(hard_effective)
        others = split(rest, 2)
        raw.append((w, 0, HARD_LITRES, HARD_PRICE, "receipt", True))
        for j, q in enumerate(others, start=1):
            raw.append((w, j, float(q), None, None, False))
    else:
        for j, q in enumerate(split(total, rng.choice([2, 3]))):
            raw.append((w, j, float(q), None, None, False))

# Exactly 70% of the normal purchases are paid by transfer, 30% cash with a receipt.
n_normal = sum(1 for row in raw if not row[5])
n_bank = round(0.7 * n_normal)
normal_sources = ["bank_alert"] * n_bank + ["receipt"] * (n_normal - n_bank)
rng.shuffle(normal_sources)

purchases = []
eff_prices: list[float] = []
week_effective = {w: 0.0 for w in range(1, N_WEEKS + 1)}
for n, (w, j, q, price, source, is_hard) in enumerate(raw, start=1):
    day = START + timedelta(weeks=w - 1, days=min(6, j * 3 + rng.randint(0, 2)))
    if price is None:
        price = round(PRICE * (1 + rng.gauss(0, 0.02)), -1)
    if source is None:
        source = normal_sources.pop()
    amount = q * price
    if is_hard:
        bank = HARD_BANK
        eff_litres = bank / price
        gap_pct = 100 * (bank - amount) / amount
        hard_dev = abs(amount - bank) / bank
        assert hard_dev > 0.02
        message = (
            f"Receipt says {fmt_naira(amount)}; bank alert says {fmt_naira(bank)} "
            f"(−{abs(gap_pct):.0f}%)."
        )
    else:
        bank = amount if source == "bank_alert" else None
        eff_litres = q
        gap_pct = 0.0 if bank is not None else None
        message = None
    eff_price = (bank if bank is not None else amount) / eff_litres
    recent = eff_prices[-3:]
    vs_median = (
        100 * (eff_price - statistics.median(recent)) / statistics.median(recent)
        if recent
        else None
    )
    soft = vs_median is not None and abs(vs_median) > 10
    eff_prices.append(eff_price)
    week_effective[w] += eff_litres
    purchases.append(
        {
            "id": f"sm-p{n:03d}",
            "date": day.isoformat(),
            "litres": r1(q),
            "unit_price": naira(price),
            "amount_paid": naira(amount),
            "bank_amount": None if bank is None else naira(bank),
            "source": source,
            "confidence": None,
            "confirmed": True,
            "check": {
                "hard_flag": is_hard,
                "hard_gap_pct": None if gap_pct is None else r1(gap_pct),
                "soft_warning": soft,
                "price_vs_median_pct": None if vs_median is None else r1(vs_median),
                "message": message,
            },
            "image_url": None,
            "_week": w,
            "_effective_litres": eff_litres,
        }
    )

for w in range(1, N_WEEKS + 1):
    assert week_effective[w] == 5 * round(litres[w - 1] / 5), (w, week_effective[w])
    ws = START + timedelta(weeks=w - 1)
    assert all(
        ws <= date.fromisoformat(p["date"]) < ws + timedelta(days=7)
        for p in purchases
        if p["_week"] == w
    )
hard = [p for p in purchases if p["check"]["hard_flag"]]
assert len(hard) == 1 and hard[0]["_week"] == HARD_WEEK
assert hard[0]["check"]["hard_gap_pct"] == -18.0
assert not any(p["check"]["soft_warning"] for p in purchases)

flag_purchase_ids = [p["id"] for p in hard] + [
    p["id"] for p in purchases if p["_week"] in window and not p["check"]["hard_flag"]
]


def spent(p: dict) -> float:
    return p["bank_amount"] if p["bank_amount"] is not None else p["amount_paid"]


totals = {
    "litres_bought": r1(sum(p["_effective_litres"] for p in purchases)),
    "naira_spent": naira(sum(spent(p) for p in purchases)),
    "weeks": N_WEEKS,
}

# --- Business summaries -------------------------------------------------------

supermarket = {
    "id": "supermarket",
    "name": "Bello Supermarket",
    "city": "Surulere, Lagos",
    "sector": "retail with cooling",
    "is_synthetic": True,
    "generator_kva": KVA,
    "headline": f"{fmt_naira(flag_naira)} unaccounted since week {start_week}",
    "state": "drift",
}
demo = [
    supermarket,
    {
        "id": "print_press",
        "name": "Adeyemi Print Press",
        "city": "Ojota, Lagos",
        "sector": "printing",
        "is_synthetic": True,
        "generator_kva": 20,
        "headline": "No anomaly found",
        "state": "clean",
    },
    {
        "id": "cold_room",
        "name": "Okafor Cold Room",
        "city": "Mile 12, Lagos",
        "sector": "cold storage",
        "is_synthetic": True,
        "generator_kva": 60,
        "headline": "Generator about twice the size it needs",
        "state": "oversized",
    },
]

chart = {
    "business": supermarket,
    "generator": generator,
    "calibration": calibration,
    "baseline": {"lph": I0, "sigma": r3(sigma), "k": K, "h": H},
    "weeks": weeks,
    "flags": [
        {
            "start_week": start_week,
            "detected_week": detected_week,
            "litres": r1(flag_litres),
            "naira": naira(flag_naira),
            "co2_kg": r1(flag_co2),
            "load_check": {
                "temp_anomaly_c": None,
                "equipment_changes": [],
                "explained_by_load": False,
            },
            "causes": CAUSES,
            "purchase_ids": flag_purchase_ids,
        }
    ],
    "totals": totals,
    "price_per_litre": PRICE,
}

# --- Ladder -------------------------------------------------------------------

hours_week = statistics.mean(HOURS)
flag_weeks = len(window)

# Rung 1: fuel control. Saving = unaccounted litres per week x price.
fc_l_week = flag_litres / flag_weeks
fc_l_month = fc_l_week * WEEKS_PER_MONTH
fuel_control = {
    "rank": 1,
    "key": "fuel_control",
    "name": "Weekly fuel-control routine",
    "summary": "Log every delivery and the hour meter each week, and match receipts to bank alerts.",
    "capex_naira": 0,
    "naira_per_month": naira(fc_l_month * PRICE),
    "litres_per_month": r1(fc_l_month),
    "co2_kg_per_month": r1(fc_l_month * CO2_PER_L),
    "payback_months": 0,
    "detail": {
        "excess_litres_per_week": r1(fc_l_week),
        "flag_start_week": start_week,
        "flag_weeks": flag_weeks,
    },
    "assumptions": [
        "Assumes the flagged excess stops once the routine starts",
        f"Diesel at {fmt_naira(PRICE)} per litre",
    ],
    "is_illustrative_cost": False,
}

# Rung 2: right-size. Saving = (F_old - F_new at the same load) x hours x price.
need_kva = load_kw * HEADROOM / PF
to_kva = min(s for s in KVA_SIZES if s >= need_kva)
assert to_kva == 30, to_kva
to_rated = to_kva * PF
f_old = F0 * rated_kw + F1 * load_kw
f_new = F0 * to_rated + F1 * load_kw
rs_l_week = (f_old - f_new) * hours_week
rs_l_month = rs_l_week * WEEKS_PER_MONTH
right_size = {
    "rank": 2,
    "key": "right_size",
    "name": "Right-size the generator",
    "summary": f"Swap the {KVA} kVA generator for a {to_kva} kVA one sized to the measured load.",
    "capex_naira": None,
    "naira_per_month": naira(rs_l_month * PRICE),
    "litres_per_month": r1(rs_l_month),
    "co2_kg_per_month": r1(rs_l_month * CO2_PER_L),
    "payback_months": None,
    "detail": {
        "from_kva": KVA,
        "to_kva": to_kva,
        "load_kw": r1(load_kw),
        "headroom": HEADROOM,
        "lph_before": r3(f_old),
        "lph_after": r3(f_new),
        "litres_per_week": r1(rs_l_week),
    },
    "assumptions": [
        f"Same {load_kw:.1f} kW average load as the calibration run",
        f"Keeps {HEADROOM:.1f}x headroom for cooling start-up",
        f"{hours_week:.0f} generator hours a week",
        "Enter a real quote for the smaller generator",
    ],
    "is_illustrative_cost": False,
}

# Rung 3: solar for daytime load. Saving = daytime hours displaced x intensity x price.
day_hours_week = DAY_HOURS_PER_DAY * DAYS_PER_WEEK
so_l_week = day_hours_week * I0
so_l_month = so_l_week * WEEKS_PER_MONTH
solar = {
    "rank": 3,
    "key": "solar_daytime",
    "name": "Solar for daytime load",
    "summary": "Cover daytime load with solar so the generator runs only outside sun hours.",
    "capex_naira": None,
    "naira_per_month": naira(so_l_month * PRICE),
    "litres_per_month": r1(so_l_month),
    "co2_kg_per_month": r1(so_l_month * CO2_PER_L),
    "payback_months": None,
    "detail": {
        "daytime_hours_per_week": day_hours_week,
        "daytime_load_kw": r1(load_kw),
        "baseline_lph": I0,
    },
    "assumptions": [
        f"{DAY_HOURS_PER_DAY} daytime generator hours a day, {DAYS_PER_WEEK} days a week",
        f"Displaced fuel at the {I0} L/h baseline",
        "System size waits for NASA POWER peak sun hours",
        "Enter a real quote per kWp",
    ],
    "is_illustrative_cost": False,
}
ladder = [fuel_control, right_size, solar]

# --- Financing ----------------------------------------------------------------

monthly = WEEKS_PER_MONTH / N_WEEKS  # 12-week total -> monthly
bank_total = sum(p["bank_amount"] for p in purchases if p["bank_amount"] is not None)
cash_total = sum(p["amount_paid"] for p in purchases if p["bank_amount"] is None)
bank_m, cash_m = bank_total * monthly, cash_total * monthly
cap_m = full_load * hours_week * WEEKS_PER_MONTH * PRICE
capped = bank_m + cash_m > cap_m
verified_m = min(bank_m + cash_m, cap_m)
saving = right_size["naira_per_month"]
max_payment = saving / MIN_RATIO
r = RATE_PCT / 100 / 12
max_principal = max_payment * (1 - (1 + r) ** -TENOR) / r
pmt_check = max_principal * r / (1 - (1 + r) ** -TENOR)
assert math.isclose(pmt_check, max_payment)
assert not capped

financing = {
    "verified_monthly_spend": naira(verified_m),
    "bank_verified": naira(bank_m),
    "receipted_cash": naira(cash_m),
    "physics_cap_monthly": naira(cap_m),
    "capped": capped,
    "chosen_rung": "right_size",
    "projected_monthly_saving": saving,
    "min_coverage_ratio": MIN_RATIO,
    "annual_rate_pct": RATE_PCT,
    "tenor_months": TENOR,
    "max_affordable_payment": naira(max_payment),
    "max_principal": naira(max_principal),
    "coverage_ratio_at_quote": None,
    "readiness": "fix_waste_first",
    "reasons": [
        f"Fuel use has drifted above baseline since week {start_week}, "
        "and the load check does not explain it. Fix the waste before financing.",
        "Illustrative lender terms; the lender sets these",
    ],
}

# --- Validate and write -------------------------------------------------------

for p in purchases:
    del p["_week"], p["_effective_litres"]

BANNED = ["theft", "fraud", "stolen", "caught", "proven"]
outputs = {
    "demo.json": (demo, BusinessSummary, True),
    "chart.supermarket.json": (chart, ControlChart, False),
    "purchases.supermarket.json": (purchases, Purchase, True),
    "ladder.supermarket.json": (ladder, Rung, True),
    "financing.supermarket.json": (financing, Financing, False),
}
MOCKS.mkdir(exist_ok=True)
for name, (data, model, many) in outputs.items():
    for item in data if many else [data]:
        model.model_validate(item)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    assert not any(b in text.lower() for b in BANNED), name
    (MOCKS / name).write_text(text, encoding="utf-8")

print(f"sigma            {sigma:.4f} (std {statistics.stdev(INTENSITY[:CLEAN_WEEKS]):.4f}, floor {SIGMA_FLOOR_FRAC * I0:.4f})")
print("cusum            " + ", ".join(f"{c:.2f}" for c in cusum))
print(f"flag start       week {start_week}")
print(f"flag detected    week {detected_week}")
print(f"flag window      weeks {start_week}-{last_flagged} ({flag_weeks} weeks)")
print(f"flag litres      {flag_litres:.1f} L")
print(f"flag naira       {fmt_naira(flag_naira)}")
print(f"flag CO2         {flag_co2:.1f} kg")
print(f"wrote            {', '.join(outputs)}")
