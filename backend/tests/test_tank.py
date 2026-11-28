import math

import pytest

from engine.tank import horizontal_cylinder_litres

R, L = 40.0, 150.0
FULL = math.pi * R * R * L / 1000


def test_empty_half_full():
    assert horizontal_cylinder_litres(0, R, L) == pytest.approx(0)
    assert horizontal_cylinder_litres(R, R, L) == pytest.approx(FULL / 2)
    assert horizontal_cylinder_litres(2 * R, R, L) == pytest.approx(FULL)


def test_height_fraction_is_not_volume_fraction():
    quarter = horizontal_cylinder_litres(R / 2, R, L)
    assert quarter < FULL / 4
    # symmetric: V(h) + V(2R - h) = full
    assert quarter + horizontal_cylinder_litres(1.5 * R, R, L) == pytest.approx(FULL)


def test_dip_is_clipped_and_bad_tank_raises():
    assert horizontal_cylinder_litres(999, R, L) == pytest.approx(FULL)
    with pytest.raises(ValueError):
        horizontal_cylinder_litres(10, 0, L)
