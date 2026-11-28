"""Every endpoint returns JSON matching the contract."""

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from app.main import app
from app.schemas import BusinessSummary, ControlChart, ErrorResponse, Financing, Health, Purchase, Rung

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert Health.model_validate(r.json()).ok is True


def test_demo():
    r = client.get("/demo")
    assert r.status_code == 200
    demo = TypeAdapter(list[BusinessSummary]).validate_python(r.json())
    assert [b.id for b in demo] == ["supermarket", "print_press", "cold_room"]


@pytest.mark.parametrize(
    "endpoint, model",
    [
        ("chart", ControlChart),
        ("purchases", list[Purchase]),
        ("ladder", list[Rung]),
        ("financing", Financing),
    ],
)
def test_business_endpoints(endpoint, model):
    r = client.get(f"/businesses/supermarket/{endpoint}")
    assert r.status_code == 200
    TypeAdapter(model).validate_python(r.json())


@pytest.mark.parametrize("path", ["/businesses/nope/chart", "/businesses/cold_room/ladder", "/nowhere"])
def test_not_found_uses_error_model(path):
    r = client.get(path)
    assert r.status_code == 404
    body = ErrorResponse.model_validate(r.json())
    assert body.error.code == "not_found"
    assert "field" not in r.json()["error"]


def test_cors_allows_localhost():
    r = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
