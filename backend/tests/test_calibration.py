import pytest

from engine.calibration import compute_calibration


def test_supermarket_calibration(gen40):
    c = compute_calibration(1000, 1005, 21.5, gen40)
    assert c.baseline_lph == pytest.approx(4.3)
    assert c.implied_load_kw == pytest.approx(11.88, abs=0.01)
    assert c.implied_load_pct == pytest.approx(37, abs=0.5)
    assert c.plausibility == "inside"
    assert "inside the expected range" in c.message


def test_implausible_calibration_asks_for_a_rerun(gen40):
    c = compute_calibration(1000, 1002, 40, gen40)  # 20 L/h on a 32 kW set
    assert c.plausibility == "above"
    assert "repeat the calibration" in c.message


@pytest.mark.parametrize(
    "start, end, litres",
    [(1005, 1005, 21.5), (1005, 1000, 21.5), (1000, 1001.5, 10), (1000, 1005, 0), (1000, 1005, -1)],
)
def test_bad_calibration_raises(gen40, start, end, litres):
    with pytest.raises(ValueError):
        compute_calibration(start, end, litres, gen40)
