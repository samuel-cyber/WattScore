"""In-memory store of raw business inputs, seeded from data/demo.

Everything derived is recomputed by the engine on read. Reset restores a deep copy
of the seed. "Start your own" businesses live until the server restarts.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from engine.inputs import BusinessInputs
from engine.pipeline import Analysis, LadderOverrides, analyse, series_dates
from engine.weather import city_key

from app.errors import ApiError, not_found

DATA = Path(__file__).resolve().parents[1] / "data"
SCENARIOS = ("supermarket", "print_press", "cold_room")
MAX_NEW_BUSINESSES = 50


class Store:
    def __init__(
        self,
        demo_dir: Path = DATA / "demo",
        cache_dir: Path = DATA / "cache",
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.cache_dir = cache_dir
        self.clock: Callable[[], datetime] = clock or (lambda: datetime.now(timezone.utc))
        self.lock = threading.RLock()
        self._seeds = {
            sc: BusinessInputs.model_validate_json((demo_dir / f"{sc}.json").read_text("utf-8"))
            for sc in SCENARIOS
        }
        self._power: dict[str, dict[str, Any]] = {}
        self.businesses: dict[str, BusinessInputs] = {
            sc: seed.model_copy(deep=True) for sc, seed in self._seeds.items()
        }

    # --- reads -------------------------------------------------------------

    def today(self) -> date:
        return self.clock().date()

    def get(self, business_id: str) -> BusinessInputs:
        try:
            return self.businesses[business_id]
        except KeyError:
            raise not_found(f"No business with id '{business_id}'.") from None

    def power(self, city: str) -> dict[str, Any] | None:
        key = city_key(city)
        if key not in self._power:
            path = self.cache_dir / f"power_{key}.json"
            if not path.exists():
                return None
            self._power[key] = json.loads(path.read_text("utf-8"))
        return self._power[key]

    def analyse(self, business_id: str, overrides: LadderOverrides | None = None) -> Analysis:
        with self.lock:
            inputs = self.get(business_id).model_copy(deep=True)
        return analyse(inputs, self.power(inputs.city), overrides)

    def all_ids(self) -> list[str]:
        with self.lock:
            return list(self.businesses)

    def next_week_start(self, business_id: str) -> date | None:
        """Start of the first week after the current series (where a re-baseline applies)."""
        start, n = series_dates(self.get(business_id))
        return None if start is None else start + timedelta(weeks=n)

    # --- writes ------------------------------------------------------------

    def reset(self, scenario: str) -> None:
        if scenario not in self._seeds:
            raise not_found(f"No demo scenario '{scenario}'.")
        with self.lock:
            self.businesses[scenario] = self._seeds[scenario].model_copy(deep=True)

    def create(self, inputs_without_id: dict[str, Any]) -> str:
        with self.lock:
            if len(self.businesses) - len(SCENARIOS) >= MAX_NEW_BUSINESSES:
                raise ApiError(
                    429, "rate_limited", "Too many new businesses on this demo server. Try later."
                )
            business_id = f"b-{uuid.uuid4().hex[:8]}"
            self.businesses[business_id] = BusinessInputs(id=business_id, **inputs_without_id)
            return business_id

    def update(self, business_id: str, change: Callable[[BusinessInputs], None]) -> None:
        """Apply `change` to a copy and keep it only if it still validates."""
        with self.lock:
            draft = self.get(business_id).model_copy(deep=True)
            change(draft)
            self.businesses[business_id] = BusinessInputs.model_validate(draft.model_dump())
