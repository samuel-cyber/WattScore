import pytest

from engine.fuel_curve import (
    build_generator,
    fuel_rate,
    full_load_rate,
    implied_load_kw,
    no_load_rate,
    plausibility,
    rated_kw,
)

F0, F1 = 0.033, 0.273


def test_rated_kw():
    assert rated_kw(40) == pytest.approx(32.0)
    assert rated_kw(60, 0.8) == pytest.approx(48.0)


def test_fuel_rate_at_supermarket_load():
    assert fuel_rate(11.9, 32, F0, F1) == pytest.approx(4.30, abs=0.01)


def test_full_and_no_load():
    assert full_load_rate(32, F0, F1) == pytest.approx(9.79, abs=0.01)
    assert no_load_rate(32, F0) == pytest.approx(1.056)


def test_implied_load_inverts_fuel_rate():
    assert implied_load_kw(fuel_rate(11.9, 32, F0, F1), 32, F0, F1) == pytest.approx(11.9)


def test_implied_load_is_clipped():
    assert implied_load_kw(0.1, 32, F0, F1) == 0.0
    assert implied_load_kw(50.0, 32, F0, F1) == 32.0


@pytest.mark.parametrize(
    "lph, expected",
    [(0.5, "below"), (0.8, "inside"), (4.3, "inside"), (12.2, "inside"), (12.3, "above")],
)
def test_plausibility_with_25pct_margin(lph, expected):
    # range = [1.056 * 0.75, 9.792 * 1.25] = [0.792, 12.24]
    assert plausibility(lph, 32, F0, F1) == expected


def test_build_generator():
    g = build_generator(40)
    assert g.rated_kw == pytest.approx(32)
    assert g.full_load_lph == pytest.approx(9.792)
    assert g.no_load_lph == pytest.approx(1.056)
