"""Receipt, ledger and bank-alert extraction with a vision LLM.

Flow: size and type check -> sha256 cache lookup -> vision model with a JSON-schema
output (one retry) -> Pydantic validation -> masking -> draft purchases with checks.

Provider (LLM_PROVIDER): "aimlapi" (default) calls AI/ML API's OpenAI-compatible
chat completions at LLM_BASE_URL with the openai SDK; "anthropic" calls the Claude API
with the anthropic SDK. LLM_MODEL picks the model; LLM_API_KEY is required for both.

Rules:
- The model only reads; it never calculates. Every value is checked here.
- Uploaded files stay in memory and are never written to disk. Only the synthetic
  golden images have extractions cached on disk (data/cache/extract/{sha256}.json);
  other uploads are cached in memory for this process only.
- Any 10-digit run (an account number) is masked to its last 4 digits.
- Logs carry the hash prefix and counts only, never content.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
from collections import OrderedDict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

import struct
import zlib

import anthropic
import openai
import pypdfium2 as pdfium
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.errors import ApiError
from app.schemas import ExtractResponse, Purchase, PurchaseCheck

log = logging.getLogger("wattscore.extract")

MAX_BYTES = 8 * 1024 * 1024
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "cache" / "extract"
PROVIDERS = ("aimlapi", "anthropic")
DEFAULT_PROVIDER = "aimlapi"
DEFAULT_MODELS = {
    # Cheapest vision model on our AI/ML API account that takes image_url and json_schema.
    "aimlapi": "anthropic/claude-haiku-5-5",
    "anthropic": "claude-sonnet-5-5",
}
DEFAULT_BASE_URL = "https://api.aimlapi.com/v1"
TIMEOUT_S = 25.0
MAX_TOKENS = 16000  # anthropic path (adaptive thinking shares this budget)
OPENAI_MAX_TOKENS = 4096  # aimlapi path: a page of purchases is far below this
PDF_RENDER_SCALE = 2.0  # 144 dpi
PDF_MAX_SIDE_PX = 2400
REVIEW_CONFIDENCE = 0.7
FLAGGED_CONFIDENCE = 0.6  # rows failing a check are capped below 0.7 so the UI highlights them
ARITHMETIC_TOL = 0.02
MAX_AGE_DAYS = 90
MEMORY_CACHE_SIZE = 200

ACCOUNT_RE = re.compile(r"(?<!\d)\d{10}(?!\d)")


# --- Model output ------------------------------------------------------------


class ExtractedRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date | None
    vendor: str | None
    fuel_type: Literal["diesel", "petrol", "unknown"]
    litres: float | None = Field(default=None, ge=0)
    unit_price_naira: float | None = Field(default=None, ge=0)
    amount_paid_naira: float | None = Field(default=None, ge=0)
    payment_method: Literal["cash", "transfer", "pos", "unknown"]
    source: Literal["receipt", "ledger", "bank_alert"]
    confidence: float = Field(ge=0, le=1)
    raw_text: str


class ExtractionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchases: list[ExtractedRow]


def _nullable(t: str) -> dict[str, Any]:
    return {"type": [t, "null"]}


OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "purchases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {**_nullable("string"), "description": "YYYY-MM-DD as written"},
                    "vendor": _nullable("string"),
                    "fuel_type": {"type": "string", "enum": ["diesel", "petrol", "unknown"]},
                    "litres": _nullable("number"),
                    "unit_price_naira": _nullable("number"),
                    "amount_paid_naira": _nullable("number"),
                    "payment_method": {
                        "type": "string", "enum": ["cash", "transfer", "pos", "unknown"],
                    },
                    "source": {"type": "string", "enum": ["receipt", "ledger", "bank_alert"]},
                    "confidence": {"type": "number"},
                    "raw_text": {"type": "string"},
                },
                "required": [
                    "date", "vendor", "fuel_type", "litres", "unit_price_naira",
                    "amount_paid_naira", "payment_method", "source", "confidence", "raw_text",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["purchases"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You read photos of fuel records for small Nigerian businesses that run diesel generators: printed filling-station receipts, handwritten ledger pages, and bank or POS alert screenshots. You return one row per fuel purchase.

Extract only what is visibly written. Use null for anything unreadable. Do not infer missing values: never compute litres, a unit price or an amount from the other two, and never guess a date.

For each row:
- date: the purchase date as YYYY-MM-DD, or null if it is not legible.
- litres, unit_price_naira, amount_paid_naira: numbers exactly as written, without currency symbols or thousands separators.
- fuel_type: "diesel" for diesel or AGO, "petrol" for petrol or PMS, otherwise "unknown".
- source: "receipt" for a printed receipt, "ledger" for a handwritten book or sheet, "bank_alert" for a bank or POS notification. A bank alert shows money that left the account; put its amount in amount_paid_naira.
- payment_method: as shown, or "unknown".
- confidence: from 0 to 1, how sure you are that every value in the row is read correctly. Lower it for smudged, cramped or ambiguous handwriting.
- raw_text: the text you read for this row. For any account number, write only the last 4 digits.

If the image holds no fuel purchase, return an empty list.

Examples:
1. A printed receipt "SAMPLE FILLING STATION ... 14/11/2026 ... AGO 120.00 L x 1,760.00 = 211,200.00 ... PAID: CASH" gives {"date": "2026-11-14", "vendor": "Sample Filling Station", "fuel_type": "diesel", "litres": 120.0, "unit_price_naira": 1760.0, "amount_paid_naira": 211200.0, "payment_method": "cash", "source": "receipt", "confidence": 0.97, "raw_text": "AGO 120.00 L x 1,760.00 = 211,200.00 PAID: CASH"}.
2. A ledger line "20/11 diesel 95L @1750 = 166,250 (cash)" where the 9 could be a 4 gives {"date": "2026-11-20", "vendor": null, "fuel_type": "diesel", "litres": 95.0, "unit_price_naira": 1750.0, "amount_paid_naira": 166250.0, "payment_method": "cash", "source": "ledger", "confidence": 0.6, "raw_text": "20/11 diesel 95L @1750 = 166,250 (cash)"}.
3. A bank alert "Debit NGN 358,750.00 ... Acct: ******6789 ... TRF/AGO DIESEL ... 27-Oct-2026" gives {"date": "2026-10-27", "vendor": null, "fuel_type": "diesel", "litres": null, "unit_price_naira": null, "amount_paid_naira": 358750.0, "payment_method": "transfer", "source": "bank_alert", "confidence": 0.98, "raw_text": "Debit NGN 358,750.00 Acct ******6789 TRF/AGO DIESEL 27-Oct-2026"}."""

USER_PROMPT = "Extract every fuel purchase in this record."


# --- Errors ------------------------------------------------------------------


class ModelOutputError(Exception):
    """The model answered, but not with a usable extraction (retryable once)."""


def extraction_failed(status: int = 502) -> ApiError:
    return ApiError(
        status, "extraction_failed", "We couldn't read this one. Enter it by hand."
    )


# --- Helpers -----------------------------------------------------------------


def mask_accounts(text: str) -> str:
    """Replace every 10-digit run with ****** plus its last 4 digits."""
    return ACCOUNT_RE.sub(lambda m: "******" + m.group(0)[-4:], text)


def sniff(data: bytes) -> Literal["image/png", "image/jpeg", "application/pdf"] | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def first_pdf_page(data: bytes) -> bytes:
    """A one-page PDF holding only the first page, built in memory."""
    try:
        src = pdfium.PdfDocument(data)
    except pdfium.PdfiumError:
        raise ApiError(422, "validation", "This PDF can't be opened.", "file") from None
    if len(src) == 0:
        raise ApiError(422, "validation", "This PDF has no pages.", "file")
    out = pdfium.PdfDocument.new()
    out.import_pages(src, [0])
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def render_first_page_png(pdf: bytes) -> bytes:
    """The PDF's first page as a PNG, rendered in memory (no Pillow needed)."""
    page = pdfium.PdfDocument(pdf)[0]
    w, h = page.get_size()
    scale = min(PDF_RENDER_SCALE, PDF_MAX_SIDE_PX / max(w, h, 1))
    bitmap = page.render(scale=scale, rev_byteorder=True)  # RGB(A) byte order
    channels = bitmap.n_channels
    color = {3: 2, 4: 6, 1: 0}[channels]
    width, height, stride = bitmap.width, bitmap.height, bitmap.stride
    buf = bytes(bitmap.buffer)
    rows = b"".join(
        b"\x00" + buf[y * stride: y * stride + width * channels] for y in range(height)
    )

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 6))
        + chunk(b"IEND", b"")
    )


def provider() -> str:
    return os.environ.get("LLM_PROVIDER", "").strip().lower() or DEFAULT_PROVIDER


def model_name() -> str:
    return os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODELS.get(provider(), "")


def not_configured() -> ApiError:
    return ApiError(
        503, "extraction_failed",
        "Reading receipts isn't set up on this server. Enter the purchase by hand.",
    )


def _content_block(media_type: str, data: bytes) -> dict[str, Any]:
    b64 = base64.standard_b64encode(data).decode("ascii")
    if media_type == "application/pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": media_type, "data": b64}}
    return {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": b64}}


_client: Any = None  # anthropic.Anthropic or openai.OpenAI, built on first use


def get_client() -> Any:
    """The SDK client for LLM_PROVIDER. Retries are ours (one), never the SDK's."""
    global _client
    if _client is None:
        key = os.environ.get("LLM_API_KEY", "").strip()
        name = provider()
        if not key or name not in PROVIDERS:
            if name not in PROVIDERS:
                log.error("extract: unknown LLM_PROVIDER %r", name[:20])
            raise not_configured()
        if name == "aimlapi":
            base_url = os.environ.get("LLM_BASE_URL", "").strip() or DEFAULT_BASE_URL
            _client = openai.OpenAI(
                api_key=key, base_url=base_url, timeout=TIMEOUT_S, max_retries=0
            )
        else:
            _client = anthropic.Anthropic(api_key=key, timeout=TIMEOUT_S, max_retries=0)
    return _client


def parse_output(text: str) -> ExtractionOutput:
    """Validate the model's JSON. Tolerates a ```json fence around it."""
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1] if "\n" in body else ""
        body = body.rsplit("```", 1)[0]
    try:
        return ExtractionOutput.model_validate(json.loads(body))
    except (json.JSONDecodeError, ValidationError) as e:
        raise ModelOutputError(type(e).__name__) from None


def call_model(media_type: str, data: bytes) -> tuple[ExtractionOutput, str]:
    """One model call on the configured provider: the parsed output and the raw text."""
    if provider() == "anthropic":
        return call_anthropic(media_type, data)
    return call_aimlapi(media_type, data)


def call_aimlapi(media_type: str, data: bytes) -> tuple[ExtractionOutput, str]:
    """AI/ML API (OpenAI-compatible chat completions) with a strict JSON schema.

    The image goes as a base64 data URL. PDFs are rendered to a PNG of their first page,
    because image_url only takes images. No temperature: the schema and the cache keep
    results stable, and newer models reject sampling parameters.
    """
    if media_type == "application/pdf":
        data, media_type = render_first_page_png(data), "image/png"
    url = f"data:{media_type};base64,{base64.standard_b64encode(data).decode('ascii')}"
    response = get_client().chat.completions.create(
        model=model_name(),
        max_tokens=OPENAI_MAX_TOKENS,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": url}},
                {"type": "text", "text": USER_PROMPT},
            ]},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "fuel_purchases", "strict": True, "schema": OUTPUT_SCHEMA},
        },
    )
    if not response.choices:
        raise ModelOutputError("no choices")
    choice = response.choices[0]
    if choice.finish_reason in ("length", "content_filter"):
        raise ModelOutputError(str(choice.finish_reason))
    if getattr(choice.message, "refusal", None):
        raise ModelOutputError("refusal")
    text = choice.message.content
    if not text:
        raise ModelOutputError("no content")
    return parse_output(text), text


def call_anthropic(media_type: str, data: bytes) -> tuple[ExtractionOutput, str]:
    """Claude API. The model rejects sampling parameters, so there is no temperature;
    the JSON schema and the cache keep results stable.
    """
    response = get_client().beta.messages.create(
        model=model_name(),
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": [_content_block(media_type, data), {"type": "text", "text": USER_PROMPT}],
        }],
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
        },
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise ModelOutputError("refusal")
    if response.stop_reason == "max_tokens":
        raise ModelOutputError("max_tokens")
    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        raise ModelOutputError("no text block")
    return parse_output(text), text


RATE_LIMITED = (anthropic.RateLimitError, openai.RateLimitError)
NOT_RETRYABLE = (  # bad key, no access, bad request or unknown model: retrying won't help
    anthropic.AuthenticationError, anthropic.PermissionDeniedError,
    anthropic.BadRequestError, anthropic.NotFoundError,
    openai.AuthenticationError, openai.PermissionDeniedError,
    openai.BadRequestError, openai.NotFoundError, openai.UnprocessableEntityError,
)
RETRYABLE = (
    anthropic.APIStatusError, anthropic.APIConnectionError,
    openai.APIStatusError, openai.APIConnectionError, ModelOutputError,
)


def extract_with_retry(media_type: str, data: bytes, sha: str) -> tuple[ExtractionOutput, str]:
    """Call the model, retrying once on a failed or unusable answer."""
    for attempt in (1, 2):
        try:
            return call_model(media_type, data)
        except RATE_LIMITED:
            raise ApiError(
                429, "rate_limited", "Too many receipts at once. Wait a minute and try again."
            ) from None
        except NOT_RETRYABLE as e:
            log.error("extract sha=%s attempt=%d not retryable: %s", sha[:12], attempt, type(e).__name__)
            raise extraction_failed() from None
        except RETRYABLE as e:
            log.warning("extract sha=%s attempt=%d failed: %s", sha[:12], attempt, type(e).__name__)
    raise extraction_failed()


# --- Validation and drafts ---------------------------------------------------


def masked(output: ExtractionOutput) -> ExtractionOutput:
    rows = [
        r.model_copy(update={
            "raw_text": mask_accounts(r.raw_text),
            "vendor": mask_accounts(r.vendor) if r.vendor else r.vendor,
        })
        for r in output.purchases
    ]
    return ExtractionOutput(purchases=rows)


def to_drafts(output: ExtractionOutput, today: date, sha: str) -> list[Purchase]:
    """Draft purchases (confirmed = false) with any problems in check.message.

    Rows that fail a check have confidence capped at 0.6, so the confirm table highlights
    them. A missing date is drafted as today and flagged, because a purchase needs a date.
    """
    drafts: list[Purchase] = []
    for i, r in enumerate(output.purchases, start=1):
        notes: list[str] = []
        d = r.date
        if d is None:
            d = today
            notes.append("Date not readable; check it.")
        elif d > today:
            notes.append("Date is in the future; check it.")
        elif d < today - timedelta(days=MAX_AGE_DAYS):
            notes.append(f"Date is more than {MAX_AGE_DAYS} days old; check it.")

        litres, price, amount = r.litres, r.unit_price_naira, r.amount_paid_naira
        if litres is not None and price is not None and amount:
            gap = abs(litres * price - amount) / amount
            if gap > ARITHMETIC_TOL:
                notes.append(
                    f"Litres × price differs from the amount by {gap * 100:.0f}%; check the values."
                )

        confidence = r.confidence
        if notes:
            confidence = min(confidence, FLAGGED_CONFIDENCE)

        bank_alert = r.source == "bank_alert"
        drafts.append(
            Purchase(
                id=f"draft-{sha[:8]}-{i}",
                date=d,
                litres=litres,
                unit_price=price,
                amount_paid=amount,
                bank_amount=amount if bank_alert else None,
                source=r.source,
                confidence=confidence,
                confirmed=False,
                check=PurchaseCheck(
                    hard_flag=False, hard_gap_pct=None, soft_warning=False,
                    price_vs_median_pct=None, message=" ".join(notes) or None,
                ),
                image_url=None,
            )
        )
    return drafts


# --- Cache -------------------------------------------------------------------


class Extractor:
    """Holds the in-memory cache; the disk cache is read-only (golden images)."""

    def __init__(self, cache_dir: Path = CACHE_DIR) -> None:
        self.cache_dir = cache_dir
        self.memory: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def _cached(self, sha: str) -> dict[str, Any] | None:
        if sha in self.memory:
            self.memory.move_to_end(sha)
            return self.memory[sha]
        path = self.cache_dir / f"{sha}.json"
        if path.exists():
            return json.loads(path.read_text("utf-8"))
        return None

    def _remember(self, sha: str, entry: dict[str, Any]) -> None:
        self.memory[sha] = entry
        while len(self.memory) > MEMORY_CACHE_SIZE:
            self.memory.popitem(last=False)

    def extract(self, data: bytes, today: date) -> ExtractResponse:
        if len(data) > MAX_BYTES:
            raise ApiError(413, "validation", "Files must be 8 MB or smaller.", "file")
        media_type = sniff(data)
        if media_type is None:
            raise ApiError(415, "validation", "Upload a JPG, PNG or PDF.", "file")
        sha = hashlib.sha256(data).hexdigest()

        entry = self._cached(sha)
        cached = entry is not None
        if entry is None:
            payload = first_pdf_page(data) if media_type == "application/pdf" else data
            output, raw = extract_with_retry(media_type, payload, sha)
            output = masked(output)
            entry = {
                "model": model_name(),
                "raw_response": mask_accounts(raw),
                "output": output.model_dump(mode="json"),
            }
            self._remember(sha, entry)

        output = ExtractionOutput.model_validate(entry["output"])
        drafts = to_drafts(masked(output), today, sha)
        log.info("extract sha=%s cached=%s rows=%d", sha[:12], cached, len(drafts))
        return ExtractResponse(drafts=drafts, cached=cached, model=str(entry["model"]))
