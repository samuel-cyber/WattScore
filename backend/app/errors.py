"""API errors: every non-2xx response is {"error": {"code", "message", "field"?}}."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import ErrorCode, ErrorDetail, ErrorResponse


class ApiError(Exception):
    def __init__(self, status: int, code: ErrorCode, message: str, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.detail = ErrorDetail(code=code, message=message, field=field)


def not_found(message: str) -> ApiError:
    return ApiError(404, "not_found", message)


def validation(message: str, field: str | None = None) -> ApiError:
    return ApiError(422, "validation", message, field)


def insufficient_data(message: str) -> ApiError:
    return ApiError(409, "insufficient_data", message)


def error_response(status: int, detail: ErrorDetail) -> JSONResponse:
    body = ErrorResponse(error=detail).model_dump(mode="json", exclude_none=True)
    return JSONResponse(status_code=status, content=body)


log = logging.getLogger("wattscore")
INTERNAL_MESSAGE = "Something went wrong on our side. Try again."


def install(app: FastAPI) -> None:
    """Register the error handlers. Call before adding CORS, so CORS wraps even a 500."""

    @app.middleware("http")
    async def _catch_all(request: Request, call_next):  # type: ignore[no-untyped-def]
        try:
            return await call_next(request)
        except Exception:
            # Full details stay in the server log, keyed by a request id; the client
            # gets the error model and no stack trace.
            request_id = uuid.uuid4().hex[:12]
            log.exception("unhandled error request_id=%s path=%s", request_id, request.url.path)
            return error_response(500, ErrorDetail(code="internal", message=INTERNAL_MESSAGE))

    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.detail)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return error_response(404, ErrorDetail(code="not_found", message="Not found."))
        return error_response(exc.status_code, ErrorDetail(code="validation", message=str(exc.detail)))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        loc = [str(p) for p in first.get("loc", []) if p not in ("body", "query", "path")]
        msg = str(first.get("msg", "Invalid request.")).removeprefix("Value error, ")
        return error_response(
            422, ErrorDetail(code="validation", message=msg, field=".".join(loc) or None)
        )
