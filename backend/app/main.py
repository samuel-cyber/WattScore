"""WattScore API. For now every business route serves the committed supermarket mocks."""

from __future__ import annotations

import json
import os
from functools import cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import (
    BusinessSummary,
    ControlChart,
    ErrorDetail,
    ErrorResponse,
    Financing,
    Health,
    Purchase,
    Rung,
)

VERSION = "0.1.0"
MOCKS_DIR = Path(os.environ.get("MOCKS_DIR", Path(__file__).resolve().parents[2] / "mocks"))
MOCK_BUSINESSES = {"supermarket"}

app = FastAPI(title="WattScore API", version=VERSION)

origins = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status = status
        self.detail = ErrorDetail(code=code, message=message, field=field)


def error_response(status: int, detail: ErrorDetail) -> JSONResponse:
    body = ErrorResponse(error=detail).model_dump(mode="json", exclude_none=True)
    return JSONResponse(status_code=status, content=body)


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status, exc.detail)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = "not_found" if exc.status_code == 404 else "validation"
    message = "Not found." if exc.status_code == 404 else str(exc.detail)
    return error_response(exc.status_code, ErrorDetail(code=code, message=message))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    loc = [str(p) for p in first.get("loc", []) if p not in ("body", "query", "path")]
    return error_response(
        422,
        ErrorDetail(
            code="validation",
            message=str(first.get("msg", "Invalid request.")),
            field=".".join(loc) or None,
        ),
    )


@cache
def load_mock(name: str) -> Any:
    return json.loads((MOCKS_DIR / name).read_text(encoding="utf-8"))


def business_mock(business_id: str, endpoint: str) -> Any:
    if business_id not in MOCK_BUSINESSES:
        raise ApiError(404, "not_found", f"No business with id '{business_id}'.")
    return load_mock(f"{endpoint}.{business_id}.json")


ERRORS = {404: {"model": ErrorResponse}}


@app.get("/health", response_model=Health)
def health() -> Health:
    return Health(ok=True, version=VERSION)


@app.get("/demo", response_model=list[BusinessSummary])
def demo() -> Any:
    return load_mock("demo.json")


@app.get("/businesses/{business_id}/chart", response_model=ControlChart, responses=ERRORS)
def chart(business_id: str) -> Any:
    return business_mock(business_id, "chart")


@app.get("/businesses/{business_id}/purchases", response_model=list[Purchase], responses=ERRORS)
def purchases(business_id: str) -> Any:
    return business_mock(business_id, "purchases")


@app.get("/businesses/{business_id}/ladder", response_model=list[Rung], responses=ERRORS)
def ladder(business_id: str) -> Any:
    return business_mock(business_id, "ladder")


@app.get("/businesses/{business_id}/financing", response_model=Financing, responses=ERRORS)
def financing(business_id: str) -> Any:
    return business_mock(business_id, "financing")
