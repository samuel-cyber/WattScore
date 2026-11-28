"""Build the first mocks/ for the supermarket scenario from fixed inputs.

Generator, calibration, price checks, weeks, CUSUM and flags come from backend/engine.
The ladder and financing maths stays here until engine/ladder.py and engine/finance.py
exist; then scripts/dump_mocks.py replaces this file. Rounding happens only here, at
the output boundary (litres 1 dp, naira whole numbers, other ratios 3 dp).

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
    PurchaseCheck,
    Rung,
    Week,
)
from engine.calibration import compute_calibration  # noqa: E402
from engine.constants import CO2_KG_PER_LITRE, WEEKS_PER_MONTH  # noqa: E402
from engine.cusum import H, K, estimate_sigma, extract_flags, run_cusum  # noqa: E402
from engine.fuel_curve import build_generator, fuel_rate  # noqa: E402
from engine.price_check import check_all, effective_litres  # noqa: E402
from engine.weeks import week_index, with_rolling4  # noqa: E402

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
PRICE = 1750.0
SECTOR = "retail with cooling"

KVA_SIZES = [10, 15, 20, 25, 30, 40, 50, 60, 80, 100]
HEADROOM = 2.0  # retail with cooling
DAY_HOURS_PER_DAY = 8
DAYS_PER_WEEK = 7

MIN_RATIO, RATE_PCT, TENOR = 1.3, 24.0, 24


def r1(x: float) -> float:
    return round(x, 1)


def r3(x: float) -> float:
    return round(x, 3)


def naira(x: float) -> int:
    return int(round(x))


def fmt_naira(x: float) -> str:
    return f"₦{naira(x):,}"


# --- Generator and calibration ----------------------------------------------

gen = build_generator(KVA, PF, "diesel", F0, F1)
cal = compute_calibration(CAL_START, CAL_END, CAL_LITRES, gen)
assert cal.plausibility == "inside"
assert abs(gen.full_load_lph - 9.79) < 0.01

generator = {
    "kva": KVA,
    "rated_kw": r3(gen.rated_kw),
    "power_factor": PF,
    "fuel_type": "diesel",
    "f0": F0,
    "f1": F1,
    "full_load_lph": r3(gen.full_load_lph),
    "no_load_lph": r3(gen.no_load_lph),
}
calibration = {
    "hours_start": CAL_START,
    "hours_end": CAL_END,
    "litres_refilled": CAL_LITRES,
    "baseline_lph": r3(cal.baseline_lph),
    "implied_load_kw": r1(cal.implied_load_kw),
    "implied_load_pct": r1(cal.implied_load_pct),
    "plausibility": cal.plausibility,
    "message": cal.message,
}
load_kw = cal.implied_load_kw

# --- Purchases ----------------------------------------------------------------
# Weekly totals are this week's litres rounded to 5 L, split into 2-3 deliveries.

litres = [i * h for i, h in zip(INTENSITY, HOURS)]
rng = random.Random(SEED)
HARD_WEEK = 8
HARD_LITRES, HARD_PRICE, HARD_BANK = 250.0, 1750.0, 358_750.0
HARD_EFFECTIVE = 205


def split(total: int, parts: int) -> list[int]:
    """Split a multiple of 5 into `parts` multiples of 5, each at least 20% of the total."""
    units = total // 5
    while True:
        cuts = sorted(rng.sample(range(1, units), parts - 1))
        sizes = [b - a for a, b in zip([0, *cuts], [*cuts, units])]
        if min(sizes) >= units * 0.2:
            return [s * 5 for s in sizes]


raw = []  # (week, slot, litres, unit_price, source, is_hard)
for w in range(1, N_WEEKS + 1):
    total = int(5 * round(litres[w - 1] / 5))
    if w == HARD_WEEK:
        raw.append((w, 0, HARD_LITRES, HARD_PRICE, "receipt", True))
        for j, q in enumerate(split(total - HARD_EFFECTIVE, 2), start=1):
            raw.append((w, j, float(q), None, None, False))
    else:
        for j, q in enumerate(split(total, rng.choice([2, 3]))):
            raw.append((w, j, float(q), None, None, False))

# Exactly 70% of the normal purchases are paid by transfer, 30% cash with a receipt.
n_normal = sum(1 for row in raw if not row[5])
n_bank = round(0.7 * n_normal)
normal_sources = ["bank_alert"] * n_bank + ["receipt"] * (n_normal - n_bank)
rng.shuffle(normal_sources)

BLANK_CHECK = PurchaseCheck(
    hard_flag=False, hard_gap_pct=None, soft_warning=False, price_vs_median_pct=None, message=None
)
unchecked: list[Purchase] = []
for n, (w, j, q, price, source, is_hard) in enumerate(raw, start=1):
    day = START + timedelta(weeks=w - 1, days=min(6, j * 3 + rng.randint(0, 2)))
    if price is None:
        price = round(PRICE * (1 + rng.gauss(0, 0.02)), -1)
    if source is None:
        source = normal_sources.pop()
    amount = q * price
    if is_hard:
        bank = HARD_BANK
    else:
        bank = amount if source == "bank_alert" else None
    unchecked.append(
        Purchase(
            id=f"sm-p{n:03d}",
            date=day,
            litres=q,
            unit_price=price,
            amount_paid=amount,
            bank_amount=bank,
            source=source,
            confidence=None,
            confirmed=True,
            check=BLANK_CHECK,
            image_url=None,
        )
    )

checked = check_all(unchecked)

week_effective = {w: 0.0 for w in range(1, N_WEEKS + 1)}
for p in checked:
    week_effective[week_index(p.date, START)] += effective_litres(p) or 0.0
for w in range(1, N_WEEKS + 1):
    assert week_effective[w] == 5 * round(litres[w - 1] / 5), (w, week_effective[w])
hard = [p for p in checked if p.check.hard_flag]
assert len(hard) == 1 and week_index(hard[0].date, START) == HARD_WEEK
assert effective_litres(hard[0]) == HARD_EFFECTIVE
assert hard[0].check.hard_gap_pct is not None and r1(hard[0].check.hard_gap_pct) == -18.0
assert not any(p.check.soft_warning for p in checked)

purchases = [
    {
        "id": p.id,
        "date": p.date.isoformat(),
        "litres": r1(p.litres),
        "unit_price": naira(p.unit_price),
        "amount_paid": naira(p.amount_paid),
        "bank_amount": None if p.bank_amount is None else naira(p.bank_amount),
        "source": p.source,
        "confidence": p.confidence,
        "confirmed": p.confirmed,
        "check": {
            "hard_flag": p.check.hard_flag,
            "hard_gap_pct": None if p.check.hard_gap_pct is None else r1(p.check.hard_gap_pct),
            "soft_warning": p.check.soft_warning,
            "price_vs_median_pct": (
                None if p.check.price_vs_median_pct is None else r1(p.check.price_vs_median_pct)
            ),
            "message": p.check.message,
        },
        "image_url": p.image_url,
    }
    for p in checked
]

# --- Weeks, CUSUM and flag ----------------------------------------------------
# Weekly litres are the exact intensity x hours inputs (not the 5 L-rounded purchases).

week_models = with_rolling4(
    [
        Week(
            week=w,
            start_date=START + timedelta(weeks=w - 1),
            litres=litres[w - 1],
            hours=HOURS[w - 1],
            intensity=INTENSITY[w - 1],
            rolling4=None,
            cusum=0.0,
            flagged=False,
            status="ok",
            temp_c=None,
        )
        for w in range(1, N_WEEKS + 1)
    ]
)
sigma = estimate_sigma(INTENSITY[:CLEAN_WEEKS], I0)
week_models = run_cusum(week_models, I0, sigma, K, H)
[flag] = extract_flags(week_models, I0, PRICE, checked, [], SECTOR)

assert flag.start_week == 7, flag.start_week
assert flag.detected_week == 9, flag.detected_week
assert not flag.load_check.explained_by_load
last_flagged = max(w.week for w in week_models if w.flagged)
flag_weeks = last_flagged - flag.start_week + 1

weeks = [
    {
        "week": w.week,
        "start_date": w.start_date.isoformat(),
        "litres": r1(w.litres),
        "hours": w.hours,
        "intensity": None if w.intensity is None else r3(w.intensity),
        "rolling4": None if w.rolling4 is None else r3(w.rolling4),
        "cusum": r3(w.cusum),
        "flagged": w.flagged,
        "status": w.status,
        "temp_c": w.temp_c,
    }
    for w in week_models
]


def spent(p: dict) -> float:
    return p["bank_amount"] if p["bank_amount"] is not None else p["amount_paid"]


totals = {
    "litres_bought": r1(sum(effective_litres(p) or 0.0 for p in checked)),
    "naira_spent": naira(sum(spent(p) for p in purchases)),
    "weeks": N_WEEKS,
}

# --- Business summaries -------------------------------------------------------

supermarket = {
    "id": "supermarket",
    "name": "Bello Supermarket",
    "city": "Surulere, Lagos",
    "sector": SECTOR,
    "is_synthetic": True,
    "generator_kva": KVA,
    "headline": f"{fmt_naira(flag.naira)} unaccounted since week {flag.start_week}",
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
            "start_week": flag.start_week,
            "detected_week": flag.detected_week,
            "litres": r1(flag.litres),
            "naira": naira(flag.naira),
            "co2_kg": r1(flag.co2_kg),
            "litres_at_detection": r1(flag.litres_at_detection),
            "naira_at_detection": naira(flag.naira_at_detection),
            "load_check": {
                "temp_anomaly_c": flag.load_check.temp_anomaly_c,
                "equipment_changes": flag.load_check.equipment_changes,
                "explained_by_load": flag.load_check.explained_by_load,
            },
            "causes": flag.causes,
            "purchase_ids": flag.purchase_ids,
        }
    ],
    "totals": totals,
    "price_per_litre": PRICE,
}

# --- Ladder (moves to engine/ladder.py) --------------------------------------

hours_week = statistics.mean(HOURS)

# Rung 1: fuel control. Saving = unaccounted litres per week x price.
fc_l_week = flag.litres / flag_weeks
fc_l_month = fc_l_week * WEEKS_PER_MONTH
fuel_control = {
    "rank": 1,
    "key": "fuel_control",
    "name": "Weekly fuel-control routine",
    "summary": "Log every delivery and the hour meter each week, and match receipts to bank alerts.",
    "capex_naira": 0,
    "naira_per_month": naira(fc_l_month * PRICE),
    "litres_per_month": r1(fc_l_month),
    "co2_kg_per_month": r1(fc_l_month * CO2_KG_PER_LITRE),
    "payback_months": 0,
    "detail": {
        "excess_litres_per_week": r1(fc_l_week),
        "flag_start_week": flag.start_week,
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
to_gen = build_generator(to_kva, PF, "diesel", F0, F1)
f_old = fuel_rate(load_kw, gen.rated_kw, F0, F1)
f_new = fuel_rate(load_kw, to_gen.rated_kw, F0, F1)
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
    "co2_kg_per_month": r1(rs_l_month * CO2_KG_PER_LITRE),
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
    "co2_kg_per_month": r1(so_l_month * CO2_KG_PER_LITRE),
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

# --- Financing (moves to engine/finance.py) ----------------------------------

monthly = WEEKS_PER_MONTH / N_WEEKS  # 12-week total -> monthly
bank_total = sum(p["bank_amount"] for p in purchases if p["bank_amount"] is not None)
cash_total = sum(p["amount_paid"] for p in purchases if p["bank_amount"] is None)
bank_m, cash_m = bank_total * monthly, cash_total * monthly
cap_m = gen.full_load_lph * hours_week * WEEKS_PER_MONTH * PRICE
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
        f"Fuel use has drifted above baseline since week {flag.start_week}, "
        "and the load check does not explain it. Fix the waste before financing.",
        "Illustrative lender terms; the lender sets these",
    ],
}

# --- Validate and write -------------------------------------------------------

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

print(f"sigma               {sigma:.4f}")
print("cusum               " + ", ".join(f"{w.cusum:.2f}" for w in week_models))
print(f"flag start          week {flag.start_week}")
print(f"flag detected       week {flag.detected_week}")
print(f"flag window         weeks {flag.start_week}-{last_flagged} ({flag_weeks} weeks)")
print(f"flag litres         {flag.litres:.1f} L")
print(f"flag naira          {fmt_naira(flag.naira)}")
print(f"flag CO2            {flag.co2_kg:.1f} kg")
print(f"litres at detection {flag.litres_at_detection:.1f} L")
print(f"naira at detection  {fmt_naira(flag.naira_at_detection)}")
print(f"wrote               {', '.join(outputs)}")
