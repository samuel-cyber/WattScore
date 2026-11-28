"""Tank volume from a dipstick reading."""

from __future__ import annotations

import math


def horizontal_cylinder_litres(dip_cm: float, radius_cm: float, length_cm: float) -> float:
    """Litres in a horizontal cylindrical tank filled to height `dip_cm`.

    V(h) = L * [R^2 * acos((R - h) / R) - (R - h) * sqrt(2Rh - h^2)], in cm^3 / 1000.
    The dip is clipped to [0, 2R].
    """
    if radius_cm <= 0 or length_cm <= 0:
        raise ValueError("Tank radius and length must be positive.")
    r = radius_cm
    h = min(max(dip_cm, 0.0), 2 * r)
    area = r * r * math.acos((r - h) / r) - (r - h) * math.sqrt(max(2 * r * h - h * h, 0.0))
    return area * length_cm / 1000.0
