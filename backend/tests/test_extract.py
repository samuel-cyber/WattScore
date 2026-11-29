"""Extraction: the model call is always mocked here."""

import io
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient

import app.extract as ex
import app.main as main
from app.schemas import ExtractResponse
from tests.test_api import NOW, err, fresh_store  # noqa: F401  (autouse store fixture)

GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden"
TODAY = date(2026, 11, 29)
PNG = b"\x89PNG\r\n\x1a\n" + b"not-a-golden-image"


def row(**over):
    base = {
        "date": "2026-11-20", "vendor": "Sample Station", "fuel_type": "diesel",
        "litres": 100.0, "unit_price_naira": 1750.0, "amount_paid_naira": 175000.0,
        "payment_method": "cash", "source": "receipt", "confidence": 0.95,
        "raw_text": "AGO 100 L x 1,750 = 175,000",
    }
    return {**base, **over}


def output(*rows):
    return ex.ExtractionOutput.model_validate({"purchases": list(rows)})


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Fresh extractor; the real golden cache stays readable, nothing else is written."""
    monkeypatch.setattr(main, "extractor", ex.Extractor())
    monkeypatch.setattr(ex, "_client", None)
    monkeypatch.setenv("LLM_API_KEY", "test-key")


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def model(monkeypatch):
    """Replace the model call; returns the list of calls and lets tests queue results."""
    state = SimpleNamespace(calls=[], results=[])

    def fake(media_type, data):
        state.calls.append((media_type, data))
        result = state.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result, json.dumps(result.model_dump(mode="json"))

    monkeypatch.setattr(ex, "call_model", fake)
    return state


def post(client, data: bytes, name="r.png", consent="true"):
    form = {"consent": consent} if consent is not None else {}
    return client.post("/extract", data=form, files={"file": (name, data, "application/octet-stream")})


def api_error(status):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return httpx.Response(status, request=req)


# --- consent, size, type ------------------------------------------------------------


@pytest.mark.parametrize("consent", [None, "false", ""])
def test_consent_is_required(client, model, consent):
    e = err(post(client, PNG, consent=consent), 400, "validation")
    assert e.message == "Consent is required to read this record."
    assert model.calls == []


def test_unsupported_type(client, model):
    e = err(post(client, b"GIF89a....", name="x.gif"), 415, "validation")
    assert e.field == "file" and model.calls == []


def test_too_large(client, model):
    e = err(post(client, PNG + b"0" * ex.MAX_BYTES), 413, "validation")
    assert e.field == "file" and model.calls == []


def test_missing_file(client):
    r = client.post("/extract", data={"consent": "true"})
    assert err(r, 422, "validation").field == "file"


# --- golden cache -------------------------------------------------------------------


@pytest.mark.parametrize("name, n_rows", [
    ("receipt_printed.png", 1), ("bank_alert.png", 1), ("ledger_handwritten.png", 3),
])
def test_golden_images_come_from_the_cache(client, model, name, n_rows):
    r = post(client, (GOLDEN / name).read_bytes(), name=name)
    assert r.status_code == 200, r.text
    resp = ExtractResponse.model_validate(r.json())
    assert resp.cached and model.calls == []
    assert len(resp.drafts) == n_rows
    assert all(not d.confirmed for d in resp.drafts)


def test_golden_receipt_and_alert_are_the_week8_pair(client, model):
    [receipt] = ExtractResponse.model_validate(
        post(client, (GOLDEN / "receipt_printed.png").read_bytes()).json()).drafts
    [alert] = ExtractResponse.model_validate(
        post(client, (GOLDEN / "bank_alert.png").read_bytes()).json()).drafts
    assert (receipt.date, receipt.litres, receipt.unit_price, receipt.amount_paid) == (
        date(2026, 10, 27), 250, 1750, 437500)
    assert receipt.bank_amount is None and receipt.source == "receipt"
    assert alert.source == "bank_alert" and alert.bank_amount == 358750 and alert.litres is None


def test_golden_ledger_flags_the_smudged_row(client, model):
    drafts = ExtractResponse.model_validate(
        post(client, (GOLDEN / "ledger_handwritten.png").read_bytes()).json()).drafts
    assert [d.confidence < ex.REVIEW_CONFIDENCE for d in drafts] == [False, False, True]


def test_golden_cache_masks_the_account_number():
    for path in ex.CACHE_DIR.glob("*.json"):
        text = path.read_text()
        assert "0123456789" not in text
    assert any("******6789" in p.read_text() for p in ex.CACHE_DIR.glob("*.json"))


# --- live path (mocked model) ----------------------------------------------------------


def test_live_extraction_then_memory_cache(client, model):
    model.results.append(output(row()))
    first = ExtractResponse.model_validate(post(client, PNG).json())
    assert not first.cached and first.model == ex.MODEL
    assert len(model.calls) == 1 and model.calls[0][0] == "image/png"
    [d] = first.drafts
    assert (d.litres, d.unit_price, d.amount_paid, d.source) == (100, 1750, 175000, "receipt")
    assert d.check.message is None and d.confidence == 0.95

    second = ExtractResponse.model_validate(post(client, PNG).json())
    assert second.cached and len(model.calls) == 1


def test_uploads_are_never_written_to_disk(client, model, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "extractor", ex.Extractor(cache_dir=tmp_path))
    model.results.append(output(row()))
    big = PNG + b"0" * (3 * 1024 * 1024)  # over Starlette's default 1 MB spool limit
    assert post(client, big).status_code == 200
    assert list(tmp_path.iterdir()) == []
    from starlette.formparsers import MultiPartParser
    assert MultiPartParser.spool_max_size > ex.MAX_BYTES


def test_retries_once_then_succeeds(client, model):
    model.results += [ex.ModelOutputError("bad json"), output(row())]
    assert post(client, PNG).status_code == 200
    assert len(model.calls) == 2


@pytest.mark.parametrize("failure", [
    ex.ModelOutputError("refusal"),
    anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com")),
    anthropic.InternalServerError("boom", response=api_error(500), body=None),
])
def test_two_failures_give_extraction_failed(client, model, failure):
    model.results += [failure, failure]
    e = err(post(client, PNG), 502, "extraction_failed")
    assert e.message == "We couldn't read this one. Enter it by hand."
    assert len(model.calls) == 2


def test_rate_limit_is_not_retried(client, model):
    model.results.append(anthropic.RateLimitError("slow down", response=api_error(429), body=None))
    err(post(client, PNG), 429, "rate_limited")
    assert len(model.calls) == 1


def test_auth_error_is_not_retried(client, model):
    model.results.append(anthropic.AuthenticationError("bad key", response=api_error(401), body=None))
    err(post(client, PNG), 502, "extraction_failed")
    assert len(model.calls) == 1


def test_missing_key(client, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY")
    e = err(post(client, PNG), 503, "extraction_failed")
    assert "Enter the purchase by hand" in e.message


def test_pdf_sends_only_the_first_page(client, model):
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(200, 300)
    pdf.new_page(200, 300)
    buf = io.BytesIO()
    pdf.save(buf)
    model.results.append(output(row()))
    assert post(client, buf.getvalue(), name="r.pdf").status_code == 200
    media_type, sent = model.calls[0]
    assert media_type == "application/pdf"
    assert len(pdfium.PdfDocument(sent)) == 1


# --- validation of model output ------------------------------------------------------


def drafts_for(*rows):
    return ex.to_drafts(ex.masked(output(*rows)), TODAY, "a" * 64)


def test_arithmetic_mismatch_is_flagged():
    [d] = drafts_for(row(amount_paid_naira=190000.0))
    assert d.confidence <= ex.FLAGGED_CONFIDENCE
    assert "differs from the amount by 8%" in d.check.message


def test_arithmetic_within_2pct_is_fine():
    [d] = drafts_for(row(amount_paid_naira=178000.0))
    assert d.check.message is None and d.confidence == 0.95


@pytest.mark.parametrize("when, note", [
    ("2026-12-05", "in the future"), ("2026-07-01", "more than 90 days old"),
])
def test_date_sanity(when, note):
    [d] = drafts_for(row(date=when))
    assert note in d.check.message and d.confidence <= ex.FLAGGED_CONFIDENCE


def test_missing_date_is_drafted_as_today_and_flagged():
    [d] = drafts_for(row(date=None))
    assert d.date == TODAY and "Date not readable" in d.check.message


def test_low_confidence_is_kept_for_review():
    [d] = drafts_for(row(confidence=0.5))
    assert d.confidence == 0.5 and d.check.message is None


def test_missing_values_stay_empty():
    [d] = drafts_for(row(litres=None, unit_price_naira=None))
    assert d.litres is None and d.unit_price is None and d.check.message is None


@pytest.mark.parametrize("text, expected", [
    ("Acct 0123456789 debit", "Acct ******6789 debit"),
    ("acct:0123456789.", "acct:******6789."),
    ("phone 08031234567", "phone 08031234567"),  # 11 digits: not an account number
    ("ref 123456789", "ref 123456789"),  # 9 digits
])
def test_mask_accounts(text, expected):
    assert ex.mask_accounts(text) == expected


def test_live_output_is_masked_before_caching(client, model):
    model.results.append(output(row(raw_text="TRF from 0123456789", vendor="Acct 9876543210")))
    post(client, PNG)
    entry = next(iter(main.extractor.memory.values()))
    dumped = json.dumps(entry)
    assert "0123456789" not in dumped and "9876543210" not in dumped
    assert "******6789" in dumped


def test_model_output_must_match_schema():
    with pytest.raises(Exception):
        output(row(source="email"))


# --- the real request shape (SDK client mocked) ----------------------------------------


def test_call_model_request_shape(monkeypatch):
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=json.dumps({"purchases": [row()]}))],
        )

    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.setattr(ex, "_client", fake)
    out, raw = ex.call_model("image/png", PNG)
    assert out.purchases[0].litres == 100
    assert sent["model"] == "claude-sonnet-5-5"
    assert "temperature" not in sent
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["output_config"]["format"]["schema"] == ex.OUTPUT_SCHEMA
    block = sent["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/png"
    assert "Do not infer missing values" in sent["system"]


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_call_model_rejects_unusable_stops(monkeypatch, stop_reason):
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
        create=lambda **k: SimpleNamespace(stop_reason=stop_reason, content=[]))))
    monkeypatch.setattr(ex, "_client", fake)
    with pytest.raises(ex.ModelOutputError):
        ex.call_model("image/png", PNG)


def test_client_reads_llm_api_key(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-123")
    c = ex.get_client()
    assert c.api_key == "sk-test-123" and c.max_retries == 0
