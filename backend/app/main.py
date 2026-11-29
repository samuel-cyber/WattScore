"""WattScore API: every route runs the engine over the in-memory store.

All numbers are rounded here, at the boundary (litres 1 dp, naira whole numbers).
"""

from __future__ import annotations

import os
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.formparsers import MultiPartParser
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import cors, errors, localenv
from app.errors import ApiError, insufficient_data, validation
from app.extract import MAX_BYTES as MAX_UPLOAD_BYTES, Extractor
from app.rounding import round_json
from app.schemas import (
    BusinessSummary,
    Calibration,
    CalibrationInput,
    Certificate,
    ControlChart,
    EquipmentInput,
    ErrorResponse,
    ExtractResponse,
    Financing,
    Health,
    NewBusiness,
    Portfolio,
    Purchase,
    PurchaseCheck,
    ReadingInput,
    RebaselineInput,
    Rung,
    RungKey,
)
from app.store import SCENARIOS, Store
from engine.calibration import compute_calibration
from engine.fuel_curve import build_generator
from engine.impact import portfolio as compute_portfolio
from engine.inputs import BusinessInputs, CalibrationRun, GeneratorSpec
from engine.pipeline import Analysis, LadderOverrides, certificate as build_certificate

localenv.load()  # backend/.env on developer machines; a no-op on Render

VERSION = "0.3.0"

DEFAULT_MIN_RATIO = 1.3
DEFAULT_RATE = 24.0  # illustrative; the lender sets this

app = FastAPI(title="WattScore API", version=VERSION)
errors.install(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors.allowed_origins(os.environ),
    allow_origin_regex=cors.origin_regex(os.environ),
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)
store = Store()

ERR: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (404, 409, 422, 429)
}
BLANK_CHECK = PurchaseCheck(
    hard_flag=False, hard_gap_pct=None, soft_warning=False, price_vs_median_pct=None, message=None
)


def respond(value: BaseModel | list[BaseModel] | dict[str, Any]) -> JSONResponse:
    """Serialise and round at the API boundary."""
    if isinstance(value, BaseModel):
        data: Any = value.model_dump(mode="json")
    elif isinstance(value, list):
        data = [v.model_dump(mode="json") for v in value]
    else:
        data = value
    return JSONResponse(round_json(data))


def chart_of(a: Analysis) -> ControlChart:
    if a.calibration is None:
        raise insufficient_data("Add a calibration run first.")
    return a.chart()


def require_calibration(business_id: str) -> None:
    if not store.get(business_id).calibrations:
        raise insufficient_data("Add a calibration run first.")


def check_calibration(hours_start: float, hours_end: float, litres: float, kva: float) -> None:
    try:
        compute_calibration(hours_start, hours_end, litres, build_generator(kva))
    except ValueError as e:
        field = "litres_refilled" if "Litres" in str(e) else "hours_end"
        raise validation(str(e), field) from None


def check_not_future(d: Any, field: str) -> None:
    if d > store.today():
        raise validation("Dates can't be in the future.", field)


# --- Health and demo -----------------------------------------------------------


@app.get("/health", response_model=Health)
def health() -> JSONResponse:
    return respond(Health(ok=True, version=VERSION))


@app.get("/demo", response_model=list[BusinessSummary])
def demo() -> JSONResponse:
    return respond([store.analyse(sc).summary for sc in SCENARIOS])


@app.post("/demo/{scenario}/reset", response_model=BusinessSummary, responses=ERR)
def reset(scenario: str) -> JSONResponse:
    store.reset(scenario)
    return respond(store.analyse(scenario).summary)


# --- Businesses ------------------------------------------------------------------


@app.post("/businesses", response_model=BusinessSummary, responses=ERR)
def create_business(body: NewBusiness) -> JSONResponse:
    if body.kva <= 0:
        raise validation("Generator size must be above zero.", "kva")
    if body.price_per_litre <= 0:
        raise validation("Price per litre must be above zero.", "price_per_litre")
    if not body.name.strip():
        raise validation("Enter the business name.", "name")
    business_id = store.create(
        {
            "name": body.name.strip(),
            "city": body.city,
            "sector": body.sector,
            "is_synthetic": False,
            "price_per_litre": body.price_per_litre,
            "generator": GeneratorSpec(kva=body.kva, fuel_type=body.fuel_type),
        }
    )
    return respond(store.analyse(business_id).summary)


@app.get("/businesses/{business_id}/chart", response_model=ControlChart, responses=ERR)
def chart(business_id: str) -> JSONResponse:
    return respond(chart_of(store.analyse(business_id)))


@app.post("/businesses/{business_id}/calibration", response_model=Calibration, responses=ERR)
def calibrate(business_id: str, body: CalibrationInput) -> JSONResponse:
    inputs = store.get(business_id)
    check_calibration(body.hours_start, body.hours_end, body.litres_refilled, inputs.generator.kva)

    def change(b: BusinessInputs) -> None:
        run = CalibrationRun(
            hours_start=body.hours_start, hours_end=body.hours_end,
            litres_refilled=body.litres_refilled,
        )
        if b.calibrations:  # replace the latest run's numbers, keep when it applies from
            last = b.calibrations[-1]
            b.calibrations[-1] = run.model_copy(
                update={"effective_from": last.effective_from, "note": last.note}
            )
        else:
            b.calibrations.append(run)

    store.update(business_id, change)
    a = store.analyse(business_id)
    assert a.calibration is not None
    return respond(a.calibration)


@app.post("/businesses/{business_id}/rebaseline", response_model=ControlChart, responses=ERR)
def rebaseline(business_id: str, body: RebaselineInput) -> JSONResponse:
    inputs = store.get(business_id)
    check_calibration(body.hours_start, body.hours_end, body.litres_refilled, inputs.generator.kva)
    effective = store.next_week_start(business_id) if inputs.calibrations else None

    def change(b: BusinessInputs) -> None:
        b.calibrations.append(
            CalibrationRun(
                hours_start=body.hours_start, hours_end=body.hours_end,
                litres_refilled=body.litres_refilled, effective_from=effective,
                note=body.note.strip() or None,
            )
        )

    store.update(business_id, change)
    return respond(chart_of(store.analyse(business_id)))


@app.get("/businesses/{business_id}/purchases", response_model=list[Purchase], responses=ERR)
def purchases(business_id: str) -> JSONResponse:
    return respond(store.analyse(business_id).purchases)


@app.post("/businesses/{business_id}/purchases", response_model=list[Purchase], responses=ERR)
def add_purchases(business_id: str, body: list[Purchase]) -> JSONResponse:
    store.get(business_id)
    if not body:
        raise validation("Add at least one purchase.")
    for i, p in enumerate(body):
        check_not_future(p.date, f"{i}.date")
        for name in ("litres", "unit_price", "amount_paid", "bank_amount"):
            v = getattr(p, name)
            if v is not None and v < 0:
                raise validation("Amounts can't be negative.", f"{i}.{name}")
        if p.litres is None and p.amount_paid is None and p.bank_amount is None:
            raise validation("Enter litres or an amount.", f"{i}.litres")

    added: list[str] = []

    def change(b: BusinessInputs) -> None:
        taken = {p.id for p in b.purchases}
        for p in body:
            pid = p.id
            if not pid or pid in taken:
                n = len(taken) + 1
                while (pid := f"{b.id}-p{n:03d}") in taken:
                    n += 1
            taken.add(pid)
            added.append(pid)
            b.purchases.append(
                p.model_copy(update={"id": pid, "confirmed": True, "check": BLANK_CHECK})
            )

    store.update(business_id, change)
    checked = {p.id: p for p in store.analyse(business_id).purchases}
    return respond([checked[pid] for pid in added])


@app.post("/businesses/{business_id}/readings", response_model=ControlChart, responses=ERR)
def add_reading(business_id: str, body: ReadingInput) -> JSONResponse:
    require_calibration(business_id)
    check_not_future(body.date, "date")
    if body.hours < 0:
        raise validation("Hour-meter reading can't be negative.", "hours")
    if body.dip_cm is not None and body.dip_cm < 0:
        raise validation("Dip reading can't be negative.", "dip_cm")

    def change(b: BusinessInputs) -> None:
        b.readings = [r for r in b.readings if r.date != body.date] + [body]

    store.update(business_id, change)
    return respond(chart_of(store.analyse(business_id)))


@app.post("/businesses/{business_id}/equipment", response_model=ControlChart, responses=ERR)
def add_equipment(business_id: str, body: EquipmentInput) -> JSONResponse:
    require_calibration(business_id)
    check_not_future(body.date, "date")
    if not body.description.strip():
        raise validation("Describe the equipment.", "description")
    if body.kw < 0:
        raise validation("Power can't be negative.", "kw")
    store.update(business_id, lambda b: b.equipment.append(body))
    return respond(chart_of(store.analyse(business_id)))


# --- Ladder, financing, certificate ---------------------------------------------

Money = Annotated[float | None, Query(ge=0)]


@app.get("/businesses/{business_id}/ladder", response_model=list[Rung], responses=ERR)
def ladder(
    business_id: str,
    right_size_capex: Money = None,
    solar_capex: Money = None,
    solar_cost_per_kwp: Money = None,
) -> JSONResponse:
    a = store.analyse(
        business_id, LadderOverrides(right_size_capex, solar_capex, solar_cost_per_kwp)
    )
    chart_of(a)
    return respond(a.ladder)


class LenderTerms(BaseModel):
    """Lender inputs. Defaults are illustrative; the lender sets these. A missing tenor
    means the chosen rung's default (solar 60 months, right-size 24)."""

    min_ratio: float
    rate: float
    tenor: int | None
    rung: RungKey | None
    quote: float | None


def lender_terms(
    min_ratio: Annotated[float, Query(gt=0, le=10)] = DEFAULT_MIN_RATIO,
    rate: Annotated[float, Query(ge=0, le=100)] = DEFAULT_RATE,
    tenor: Annotated[int | None, Query(ge=1, le=360)] = None,
    rung: RungKey | None = None,
    quote: Annotated[float | None, Query(gt=0)] = None,
) -> LenderTerms:
    return LenderTerms(min_ratio=min_ratio, rate=rate, tenor=tenor, rung=rung, quote=quote)


def financing_of(a: Analysis, t: LenderTerms) -> Financing:
    return a.financing(t.min_ratio, t.rate, t.tenor, t.rung, t.quote)


Terms = Annotated[LenderTerms, Depends(lender_terms)]


@app.get("/businesses/{business_id}/financing", response_model=Financing, responses=ERR)
def financing(business_id: str, terms: Terms) -> JSONResponse:
    return respond(financing_of(store.analyse(business_id), terms))


@app.get("/businesses/{business_id}/certificate", response_model=Certificate, responses=ERR)
def certificate(business_id: str, terms: Terms) -> JSONResponse:
    a = store.analyse(business_id)
    chart_of(a)
    return respond(build_certificate(a, financing_of(a, terms), store.clock(), round_json))


@app.get("/portfolio", response_model=Portfolio)
def portfolio() -> JSONResponse:
    analyses = [store.analyse(i) for i in store.all_ids()]
    result = compute_portfolio([(a.summary, a.flags) for a in analyses])
    return respond(Portfolio(**result))


# --- Extraction ----------------------------------------------------------------

# Keep uploads in memory: Starlette spools parts over 1 MB to a temp file by default.
MultiPartParser.spool_max_size = MAX_UPLOAD_BYTES + 1024 * 1024
extractor = Extractor()
CONSENT_MESSAGE = "Consent is required to read this record."


@app.post(
    "/extract",
    response_model=ExtractResponse,
    responses={c: {"model": ErrorResponse} for c in (400, 413, 415, 422, 429, 502, 503)},
)
async def extract(request: Request) -> JSONResponse:
    """multipart/form-data with `file` (jpg, png or pdf, 8 MB max) and `consent=true`."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_UPLOAD_BYTES + 64 * 1024:
        raise ApiError(413, "validation", "Files must be 8 MB or smaller.", "file")
    form = await request.form(max_files=1, max_fields=5)
    try:
        consent = str(form.get("consent", "")).strip().lower() in ("true", "1", "yes", "on")
        if not consent:
            raise ApiError(400, "validation", CONSENT_MESSAGE, "consent")
        upload = form.get("file")
        if not isinstance(upload, StarletteUploadFile):
            raise validation("Choose a file to upload.", "file")
        data = await upload.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await form.close()
    result = await run_in_threadpool(extractor.extract, data, store.today())
    return respond(result)
