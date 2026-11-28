"""Every file in mocks/ must validate against its contract model."""

import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.schemas import BusinessSummary, ControlChart, Financing, Purchase, Rung

MOCKS = Path(__file__).resolve().parents[2] / "mocks"

# Endpoint prefix of the mock file name -> the type that endpoint returns.
MODELS = {
    "demo": list[BusinessSummary],
    "chart": ControlChart,
    "purchases": list[Purchase],
    "ladder": list[Rung],
    "financing": Financing,
}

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
