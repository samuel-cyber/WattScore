"""Shared fixtures: the supermarket scenario inputs."""

import os
from datetime import date, timedelta

# Never load backend/.env in tests: a real key must not reach them, and no test calls a model.
os.environ["WATTSCORE_SKIP_DOTENV"] = "1"

import pytest

from app.schemas import Week
from engine.fuel_curve import build_generator

START = date(2026, 9, 7)
SUPERMARKET_INTENSITY = [4.28, 4.35, 4.22, 4.38, 4.31, 4.26, 4.79, 4.86, 4.80, 4.88, 4.83, 4.85]
SUPERMARKET_HOURS = 77.0


def make_weeks(intensities: list[float], hours: float = SUPERMARKET_HOURS) -> list[Week]:
    return [
        Week(
            week=n,
            start_date=START + timedelta(weeks=n - 1),
            litres=i * hours,
            hours=hours,
            intensity=i,
            rolling4=None,
            cusum=0.0,
            flagged=False,
            status="ok",
            temp_c=None,
        )
        for n, i in enumerate(intensities, start=1)
    ]


@pytest.fixture
def gen40():
    return build_generator(40)


@pytest.fixture
def supermarket_weeks():
    return make_weeks(SUPERMARKET_INTENSITY)
