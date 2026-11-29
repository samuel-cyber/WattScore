"""Pre-cache extractions for the golden images, keyed by sha256 of the image bytes.

Default: writes each image's known content (we drew the images, so this is ground
truth), labelled as such, so the demo never depends on a live model call.
--live: calls the vision model on each image instead (LLM_PROVIDER / LLM_MODEL /
LLM_API_KEY, read from backend/.env if present; one call per image, at most one retry),
saves its masked reading as-is, and prints every field that differs from the ground truth.
A wrong reading is reported, never replaced with the ground truth.

Run from the repo root:  python scripts/cache_golden_extractions.py [--live]
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import localenv  # noqa: E402
from app.extract import (  # noqa: E402
    CACHE_DIR,
    ExtractionOutput,
    extract_with_retry,
    mask_accounts,
    masked,
    model_name,
    provider,
    sniff,
)

# Values that must match the image. vendor, confidence and raw_text are shown, not judged.
CHECKED = ["date", "fuel_type", "litres", "unit_price_naira", "amount_paid_naira",
           "payment_method", "source"]
SHOWN = ["vendor", "confidence"]

GOLDEN = ROOT / "backend" / "data" / "golden"
GROUND_TRUTH_MODEL = "golden-ground-truth"

GROUND_TRUTH: dict[str, dict] = {
    "receipt_printed.png": {"purchases": [{
        "date": "2026-10-27", "vendor": "Sample Filling Station", "fuel_type": "diesel",
        "litres": 250.0, "unit_price_naira": 1750.0, "amount_paid_naira": 437500.0,
        "payment_method": "transfer", "source": "receipt", "confidence": 0.97,
        "raw_text": "SAMPLE FILLING STATION Date: 27/10/2026 AGO (Diesel) Qty: 250.00 L "
                    "Price: NGN 1,750.00 / L AMOUNT: NGN 437,500.00 Payment: TRANSFER",
    }]},
    "bank_alert.png": {"purchases": [{
        "date": "2026-10-27", "vendor": None, "fuel_type": "diesel",
        "litres": None, "unit_price_naira": None, "amount_paid_naira": 358750.0,
        "payment_method": "transfer", "source": "bank_alert", "confidence": 0.98,
        "raw_text": "SAMPLE BANK Debit Alert Acct: 0123456789 Amt: NGN 358,750.00 DR "
                    "Desc: TRF/AGO DIESEL/SAMPLE FILLING STN Date: 27-Oct-2026 10:47",
    }]},
    "ledger_handwritten.png": {"purchases": [
        {"date": "2026-11-20", "vendor": None, "fuel_type": "diesel", "litres": 95.0,
         "unit_price_naira": 1750.0, "amount_paid_naira": 166250.0, "payment_method": "cash",
         "source": "ledger", "confidence": 0.88,
         "raw_text": "20/11 diesel 95L @1750 = 166,250 cash"},
        {"date": "2026-11-24", "vendor": None, "fuel_type": "diesel", "litres": 120.0,
         "unit_price_naira": 1760.0, "amount_paid_naira": 211200.0, "payment_method": "cash",
         "source": "ledger", "confidence": 0.85,
         "raw_text": "24/11 diesel 120L @1760 = 211,200 cash"},
        {"date": "2026-11-26", "vendor": None, "fuel_type": "diesel", "litres": 80.0,
         "unit_price_naira": 1750.0, "amount_paid_naira": 140000.0, "payment_method": "pos",
         "source": "ledger", "confidence": 0.62,
         "raw_text": "26/11 di[smudged]sel 80L @1750 = 140,000 POS"},
    ]},
}


def differences(name: str, got: ExtractionOutput, truth: ExtractionOutput) -> int:
    """Print the model's reading against the ground truth; return the number of wrong values."""
    g, t = got.model_dump(mode="json")["purchases"], truth.model_dump(mode="json")["purchases"]
    wrong = 0
    if len(g) != len(t):
        print(f"  {name}: {len(g)} rows read, {len(t)} expected")
        wrong += abs(len(g) - len(t))
    for i, (gr, tr) in enumerate(zip(g, t), start=1):
        for f in CHECKED:
            mark = "ok   " if gr[f] == tr[f] else "WRONG"
            wrong += gr[f] != tr[f]
            print(f"  {name} row {i} {mark} {f:18s} read {gr[f]!r:24s} truth {tr[f]!r}")
        for f in SHOWN:
            print(f"  {name} row {i} info  {f:18s} read {gr[f]!r:24s} truth {tr[f]!r}")
    for i, extra in enumerate(g[len(t):], start=len(t) + 1):
        print(f"  {name} row {i} EXTRA {json.dumps(extra)}")
    return wrong


def main() -> None:
    live = "--live" in sys.argv
    if live:
        localenv.load()
        print(f"live run: provider {provider()}, model {model_name()}")
    total_wrong = 0
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for name, truth in GROUND_TRUTH.items():
        data = (GOLDEN / name).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        expected = masked(ExtractionOutput.model_validate(truth))
        if live:
            media_type = sniff(data)
            assert media_type is not None
            output, raw = extract_with_retry(media_type, data, sha)
            output = masked(output)
            entry = {"model": model_name(), "raw_response": mask_accounts(raw),
                     "output": output.model_dump(mode="json")}
            total_wrong += differences(name, output, expected)
        else:
            entry = {
                "model": GROUND_TRUTH_MODEL,
                "raw_response": None,
                "note": "The image's known content (synthetic golden image), not a model "
                        "response. Run with --live to replace it with the model's reading.",
                "output": expected.model_dump(mode="json"),
            }
        path = CACHE_DIR / f"{sha}.json"
        path.write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{name:24s} sha256 {sha[:12]}…  {len(entry['output']['purchases'])} rows  ({entry['model']})")
    if live:
        print(f"{total_wrong} value(s) differ from the ground truth"
              + ("; the model's reading was saved as-is, review it before committing." if total_wrong else "."))


if __name__ == "__main__":
    main()
