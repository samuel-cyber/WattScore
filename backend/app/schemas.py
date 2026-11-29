"""WattScore API contract.

These Pydantic v2 models mirror the TypeScript types in the shared contract field for
field. The frontend validates every response against the same shapes with zod, so:

- never rename or remove a field without agreeing it with the frontend;
- `X | None` with no default means "required, may be null" (TS `X | null`);
- a field with a default of None means "may be absent" (TS `field?`).

Units: money in naira, litres as numbers, dates as ISO `YYYY-MM-DD` strings.
No business logic lives here.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    """Base for every contract model: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


# --- String unions -----------------------------------------------------------

Scenario = Literal["supermarket", "print_press", "cold_room"]
WeekStatus = Literal["ok", "insufficient_data", "input_error"]
Plausibility = Literal["below", "inside", "above"]
Readiness = Literal["ready", "fix_waste_first", "not_enough_data"]
BusinessState = Literal["drift", "clean", "oversized", "new"]
FuelType = Literal["diesel", "petrol"]
PurchaseSource = Literal["receipt", "ledger", "bank_alert", "manual"]
RungKey = Literal["fuel_control", "right_size", "solar_daytime"]
ErrorCode = Literal[
    "not_found", "validation", "extraction_failed", "insufficient_data", "rate_limited", "internal"
]


# --- Core types --------------------------------------------------------------


class BusinessSummary(Contract):
    """One business card: identity plus a one-line headline and overall state."""

    id: str
    name: str
    city: str
    sector: str
    is_synthetic: bool
    generator_kva: float
    headline: str
    state: BusinessState


class Generator(Contract):
    """Generator nameplate and the HOMER linear fuel-curve coefficients."""

    kva: float
    rated_kw: float
    power_factor: float
    fuel_type: FuelType
    f0: float
    f1: float
    full_load_lph: float
    no_load_lph: float


class Calibration(Contract):
    """Result of the site's own calibration run (litres refilled over metered hours)."""

    hours_start: float
    hours_end: float
    litres_refilled: float
    baseline_lph: float
    implied_load_kw: float
    implied_load_pct: float
    plausibility: Plausibility
    message: str


class PurchaseCheck(Contract):
    """Price checks on one purchase: hard flag vs bank alert, soft flag vs recent median."""

    hard_flag: bool
    hard_gap_pct: float | None
    soft_warning: bool
    price_vs_median_pct: float | None
    message: str | None


class Purchase(Contract):
    """One diesel purchase, from a receipt, ledger, bank alert or manual entry."""

    id: str
    date: date
    litres: float | None
    unit_price: float | None
    amount_paid: float | None
    bank_amount: float | None
    """Matched bank/POS alert amount, if any."""
    source: PurchaseSource
    confidence: float | None
    confirmed: bool
    check: PurchaseCheck
    image_url: str | None


class Week(Contract):
    """One week on the control chart."""

    week: int
    start_date: date
    litres: float
    hours: float
    intensity: float | None
    rolling4: float | None
    cusum: float
    flagged: bool
    status: WeekStatus
    temp_c: float | None
    """NASA POWER mean T2M for the week."""


class LoadCheck(Contract):
    """Whether a flag can be explained by more load (equipment or heat)."""

    temp_anomaly_c: float | None
    equipment_changes: list[str]
    explained_by_load: bool


class Flag(Contract):
    """A CUSUM drift flag and the fuel, money and CO2 it represents."""

    start_week: int
    detected_week: int
    litres: float
    """Unaccounted litres from start_week to the last flagged week."""
    naira: float
    co2_kg: float
    litres_at_detection: float
    """Unaccounted litres from start_week to detected_week."""
    naira_at_detection: float
    load_check: LoadCheck
    causes: list[str]
    """Ordered; load always first."""
    purchase_ids: list[str]
    """Evidence."""


class Baseline(Contract):
    """CUSUM baseline intensity and parameters."""

    lph: float
    sigma: float
    k: float
    h: float


class Totals(Contract):
    """Totals over the charted period."""

    litres_bought: float
    naira_spent: float
    weeks: int


class ControlChart(Contract):
    """The hero response: everything the overview and chart screens need."""

    business: BusinessSummary
    generator: Generator
    calibration: Calibration
    baseline: Baseline
    weeks: list[Week]
    flags: list[Flag]
    totals: Totals
    price_per_litre: float


class Rung(Contract):
    """One fix on the ladder. Null money fields mean the user must enter a cost."""

    rank: int
    key: RungKey
    name: str
    summary: str
    capex_naira: float | None
    naira_per_month: float | None
    litres_per_month: float | None
    co2_kg_per_month: float | None
    payback_months: float | None
    detail: dict[str, int | float | str]
    """e.g. {"from_kva": 60, "to_kva": 30}."""
    assumptions: list[str]
    is_illustrative_cost: bool


class Financing(Contract):
    """Financing readiness: verified spend, saving, and what a lender could fund."""

    verified_monthly_spend: float
    bank_verified: float
    receipted_cash: float
    physics_cap_monthly: float
    capped: bool
    chosen_rung: RungKey
    projected_monthly_saving: float
    min_coverage_ratio: float
    """Lender input."""
    annual_rate_pct: float
    """Lender input."""
    tenor_months: int
    """Lender input."""
    max_affordable_payment: float
    max_principal: float
    coverage_ratio_at_quote: float | None
    readiness: Readiness
    reasons: list[str]


class Certificate(Contract):
    """Diesel Baseline Certificate: the printable summary of one business."""

    business: BusinessSummary
    generator: Generator
    calibration: Calibration
    weeks: list[Week]
    flags: list[Flag]
    financing: Financing
    ladder: list[Rung]
    method_notes: list[str]
    generated_at: datetime
    certificate_id: str


# --- Errors ------------------------------------------------------------------


class ErrorDetail(Contract):
    """Error body. `field` is omitted (not null) when the error is not about one field."""

    code: ErrorCode
    message: str
    field: str | None = None


class ErrorResponse(Contract):
    """Every non-2xx response: {"error": {"code", "message", "field"?}}."""

    error: ErrorDetail


# --- Endpoint request and response bodies ------------------------------------


class Health(Contract):
    """GET /health."""

    ok: Literal[True]
    version: str


class NewBusiness(Contract):
    """POST /businesses body."""

    name: str
    city: str
    sector: str
    kva: float
    fuel_type: FuelType
    price_per_litre: float


class CalibrationInput(Contract):
    """POST /businesses/{id}/calibration body."""

    hours_start: float
    hours_end: float
    litres_refilled: float


class RebaselineInput(Contract):
    """POST /businesses/{id}/rebaseline body."""

    note: str
    hours_start: float
    hours_end: float
    litres_refilled: float


class ReadingInput(Contract):
    """POST /businesses/{id}/readings body."""

    date: date
    hours: float
    dip_cm: float | None = None


class EquipmentInput(Contract):
    """POST /businesses/{id}/equipment body."""

    date: date
    description: str
    kw: float


class ExtractResponse(Contract):
    """POST /extract response: unconfirmed draft purchases."""

    drafts: list[Purchase]
    cached: bool
    model: str


class Portfolio(Contract):
    """GET /portfolio response."""

    businesses: list[BusinessSummary]
    litres_identified: float
    naira_identified: float
    co2_kg_identified: float
