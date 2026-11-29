"""Raw inputs for one business: what the demo JSON and the in-memory store hold.

Everything derived (weeks, flags, ladder, financing) is computed by engine.pipeline.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import EquipmentInput, FuelType, Purchase, ReadingInput


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GeneratorSpec(_Input):
    kva: float = Field(gt=0)
    power_factor: float = Field(default=0.8, gt=0, le=1)
    fuel_type: FuelType = "diesel"
    f0: float = 0.033
    f1: float = 0.273


class CalibrationRun(_Input):
    """A calibration run. `effective_from` None means from the first week;
    a re-baseline applies from its date onwards."""

    hours_start: float
    hours_end: float
    litres_refilled: float
    effective_from: date | None = None
    note: str | None = None


class BusinessInputs(_Input):
    id: str
    name: str
    city: str
    sector: str
    is_synthetic: bool
    price_per_litre: float = Field(gt=0)
    daytime_hours_per_day: float = 8
    days_per_week: float = 7
    generator: GeneratorSpec
    calibrations: list[CalibrationRun] = []
    start_date: date | None = None
    purchases: list[Purchase] = []
    readings: list[ReadingInput] = []
    equipment: list[EquipmentInput] = []
