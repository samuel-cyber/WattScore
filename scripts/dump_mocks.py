"""Regenerate mocks/ from the live engine, through the API itself.

Every mock is the exact JSON the API returns for the seeded demo data (default
lender terms, no cost overrides), so mocks and API never disagree. The certificate
clock is fixed so the files are reproducible.

Run from the repo root:  python scripts/dump_mocks.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

import app.main as main  # noqa: E402
from app.store import SCENARIOS, Store  # noqa: E402

MOCKS = ROOT / "mocks"
GENERATED_AT = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
ENDPOINTS = ["chart", "purchases", "ladder", "financing", "certificate"]
GOLDEN = ROOT / "backend" / "data" / "golden"
GOLDEN_MOCKS = {
    "receipt": "receipt_printed.png",
    "bank_alert": "bank_alert.png",
    "ledger": "ledger_handwritten.png",
}


def main_() -> None:
    main.store = Store(clock=lambda: GENERATED_AT)
    client = TestClient(main.app)

    def get(path: str) -> object:
        r = client.get(path)
        assert r.status_code == 200, (path, r.status_code, r.text)
        return r.json()

    files: dict[str, object] = {"demo.json": get("/demo"), "portfolio.json": get("/portfolio")}
    for sc in SCENARIOS:
        for ep in ENDPOINTS:
            files[f"{ep}.{sc}.json"] = get(f"/businesses/{sc}/{ep}")

    for key, image in GOLDEN_MOCKS.items():
        r = client.post(
            "/extract",
            data={"consent": "true"},
            files={"file": (image, (GOLDEN / image).read_bytes(), "image/png")},
        )
        assert r.status_code == 200 and r.json()["cached"], (image, r.status_code, r.text)
        files[f"extract.golden_{key}.json"] = r.json()

    MOCKS.mkdir(exist_ok=True)
    stale = {p.name for p in MOCKS.glob("*.json")} - set(files)
    for name in stale:
        (MOCKS / name).unlink()
    for name, data in files.items():
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        (MOCKS / name).write_text(text, encoding="utf-8")
    print(f"wrote {len(files)} mocks" + (f", removed {sorted(stale)}" if stale else ""))

    flag = files["chart.supermarket.json"]["flags"][0]  # type: ignore[index]
    print(
        f"supermarket flag: start week {flag['start_week']}, detected week {flag['detected_week']}, "
        f"{flag['litres']} L, ₦{flag['naira']:,}, {flag['co2_kg']} kg CO2 "
        f"(to detection {flag['litres_at_detection']} L, ₦{flag['naira_at_detection']:,})"
    )


if __name__ == "__main__":
    main_()
