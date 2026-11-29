"""Every file in mocks/ must validate against its contract model."""

import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.schemas import (
    BusinessSummary, Certificate, ControlChart, ExtractResponse, Financing, Portfolio, Purchase, Rung,
)

MOCKS = Path(__file__).resolve().parents[2] / "mocks"

# Endpoint prefix of the mock file name -> the type that endpoint returns.
MODELS = {
    "demo": list[BusinessSummary],
    "chart": ControlChart,
    "purchases": list[Purchase],
    "ladder": list[Rung],
    "financing": Financing,
    "certificate": Certificate,
    "portfolio": Portfolio,
    "extract": ExtractResponse,
}
SCENARIOS = ["supermarket", "print_press", "cold_room"]

MOCK_FILES = sorted(MOCKS.glob("*.json"))


def test_mocks_exist():
    assert MOCK_FILES, f"no mocks found in {MOCKS}"


@pytest.mark.parametrize("path", MOCK_FILES, ids=lambda p: p.name)
def test_mock_matches_contract(path: Path):
    endpoint = path.name.split(".")[0]
    assert endpoint in MODELS, f"no model registered for {path.name}"
    data = json.loads(path.read_text(encoding="utf-8"))
    TypeAdapter(MODELS[endpoint]).validate_python(data)


def test_demo_is_synthetic():
    demo = json.loads((MOCKS / "demo.json").read_text(encoding="utf-8"))
    assert {b["id"] for b in demo} == {"supermarket", "print_press", "cold_room"}
    assert all(b["is_synthetic"] for b in demo)


@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("endpoint", ["chart", "purchases", "ladder", "financing", "certificate"])
def test_every_scenario_has_every_mock(scenario, endpoint):
    assert (MOCKS / f"{endpoint}.{scenario}.json").exists()


@pytest.mark.parametrize("key", ["receipt", "bank_alert", "ledger"])
def test_golden_extract_mocks_exist(key):
    assert (MOCKS / f"extract.golden_{key}.json").exists()


def test_frontend_bundles_the_same_mocks():
    """frontend/public/mocks is the offline fallback; scripts/dump_mocks.py writes both."""
    bundled = MOCKS.parent / "frontend" / "public" / "mocks"
    if not bundled.exists():
        pytest.skip("no frontend checkout")
    ours = {p.name: p.read_bytes() for p in MOCKS.glob("*.json")}
    theirs = {p.name: p.read_bytes() for p in bundled.glob("*.json")}
    assert sorted(theirs) == sorted(ours)
    assert [n for n in ours if ours[n] != theirs[n]] == []
