"""Extraction: the model call is always mocked here."""

import base64
import io
import json
import os
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import openai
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
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)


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


def api_error(status, url="https://api.anthropic.com/v1/messages"):
    req = httpx.Request("POST", url)
    return httpx.Response(status, request=req)


def oai_error(status):
    return api_error(status, "https://api.aimlapi.com/v1/chat/completions")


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


def test_golden_ledger_reads_three_rows(client, model):
    # The cache holds the live model's reading. It scored the smudged 26/11 row lowest
    # (0.70), on the review threshold rather than below it, so it isn't highlighted.
    drafts = ExtractResponse.model_validate(
        post(client, (GOLDEN / "ledger_handwritten.png").read_bytes()).json()).drafts
    assert [(d.date, d.litres, d.unit_price, d.amount_paid) for d in drafts] == [
        (date(2026, 11, 20), 95, 1750, 166250),
        (date(2026, 11, 24), 120, 1760, 211200),
        (date(2026, 11, 26), 80, 1750, 140000),
    ]
    assert drafts[2].confidence == min(d.confidence for d in drafts)


def test_golden_cache_masks_the_account_number():
    for path in ex.CACHE_DIR.glob("*.json"):
        text = path.read_text()
        assert "0123456789" not in text
    assert any("******6789" in p.read_text() for p in ex.CACHE_DIR.glob("*.json"))


# --- live path (mocked model) ----------------------------------------------------------


def test_live_extraction_then_memory_cache(client, model):
    model.results.append(output(row()))
    first = ExtractResponse.model_validate(post(client, PNG).json())
    assert not first.cached and first.model == ex.model_name() == "anthropic/claude-haiku-5-5"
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
    openai.APIConnectionError(request=httpx.Request("POST", "https://api.aimlapi.com")),
    openai.APITimeoutError(request=httpx.Request("POST", "https://api.aimlapi.com")),
    openai.InternalServerError("boom", response=oai_error(500), body=None),
])
def test_two_failures_give_extraction_failed(client, model, failure):
    model.results += [failure, failure]
    e = err(post(client, PNG), 502, "extraction_failed")
    assert e.message == "We couldn't read this one. Enter it by hand."
    assert len(model.calls) == 2


@pytest.mark.parametrize("failure", [
    anthropic.RateLimitError("slow down", response=api_error(429), body=None),
    openai.RateLimitError("slow down", response=oai_error(429), body=None),
])
def test_rate_limit_is_not_retried(client, model, failure):
    model.results.append(failure)
    err(post(client, PNG), 429, "rate_limited")
    assert len(model.calls) == 1


@pytest.mark.parametrize("failure", [
    anthropic.AuthenticationError("bad key", response=api_error(401), body=None),
    openai.AuthenticationError("bad key", response=oai_error(401), body=None),
    openai.BadRequestError("bad request", response=oai_error(400), body=None),
    openai.NotFoundError("no such model", response=oai_error(404), body=None),
])
def test_auth_and_request_errors_are_not_retried(client, model, failure):
    model.results.append(failure)
    err(post(client, PNG), 502, "extraction_failed")
    assert len(model.calls) == 1


@pytest.mark.parametrize("provider", ["aimlapi", "anthropic"])
def test_missing_key(client, monkeypatch, provider):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.delenv("LLM_API_KEY")
    e = err(post(client, PNG), 503, "extraction_failed")
    assert "Enter the purchase by hand" in e.message


def test_unknown_provider_is_not_configured(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "somewhere-else")
    err(post(client, PNG), 503, "extraction_failed")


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
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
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
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
        create=lambda **k: SimpleNamespace(stop_reason=stop_reason, content=[]))))
    monkeypatch.setattr(ex, "_client", fake)
    with pytest.raises(ex.ModelOutputError):
        ex.call_model("image/png", PNG)


def test_anthropic_client_reads_llm_api_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-123")
    c = ex.get_client()
    assert isinstance(c, anthropic.Anthropic)
    assert c.api_key == "sk-test-123" and c.max_retries == 0
    assert ex.model_name() == "claude-sonnet-5-5"


# --- AI/ML API (OpenAI-compatible) path, SDK client mocked ----------------------------------


def chat_response(content, finish_reason="stop", refusal=None):
    message = SimpleNamespace(content=content, refusal=refusal)
    return SimpleNamespace(choices=[SimpleNamespace(finish_reason=finish_reason, message=message)])


@pytest.fixture
def oai(monkeypatch):
    """Fake openai client: records each request, replies with the queued responses."""
    state = SimpleNamespace(sent=[], replies=[])

    def create(**kwargs):
        state.sent.append(kwargs)
        return state.replies.pop(0)

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(ex, "_client", fake)
    return state


def test_aimlapi_is_the_default_provider():
    assert ex.provider() == "aimlapi"
    assert ex.model_name() == "anthropic/claude-haiku-5-5"


def test_aimlapi_client_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-456")
    c = ex.get_client()
    assert isinstance(c, openai.OpenAI)
    assert c.api_key == "sk-test-456" and c.max_retries == 0
    assert str(c.base_url) == "https://api.aimlapi.com/v1/"


def test_aimlapi_base_url_and_model_from_env(monkeypatch, oai):
    monkeypatch.setattr(ex, "_client", None)
    monkeypatch.setenv("LLM_BASE_URL", "https://proxy.example/v1")
    monkeypatch.setenv("LLM_MODEL", "google/gemini-3.5-flash-lite")
    assert str(ex.get_client().base_url) == "https://proxy.example/v1/"
    assert ex.model_name() == "google/gemini-3.5-flash-lite"


def test_aimlapi_request_shape(oai):
    oai.replies.append(chat_response(json.dumps({"purchases": [row()]})))
    out, raw = ex.call_model("image/jpeg", b"\xff\xd8\xffjpeg-bytes")
    assert out.purchases[0].litres == 100 and json.loads(raw)["purchases"]
    [sent] = oai.sent
    assert sent["model"] == "anthropic/claude-haiku-5-5"
    assert "temperature" not in sent
    fmt = sent["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"] == ex.OUTPUT_SCHEMA
    system, user = sent["messages"]
    assert system["role"] == "system" and "Do not infer missing values" in system["content"]
    image, text = user["content"]
    assert image["type"] == "image_url"
    assert image["image_url"]["url"] == "data:image/jpeg;base64,/9j/anBlZy1ieXRlcw=="
    assert text == {"type": "text", "text": ex.USER_PROMPT}


def test_aimlapi_sends_a_pdf_as_a_png_of_its_first_page(client, oai):
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(200, 300)
    pdf.new_page(400, 100)
    buf = io.BytesIO()
    pdf.save(buf)
    oai.replies.append(chat_response(json.dumps({"purchases": [row()]})))
    assert post(client, buf.getvalue(), name="r.pdf").status_code == 200
    url = oai.sent[0]["messages"][1]["content"][0]["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")
    png = base64.b64decode(url.split(",", 1)[1])
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    PIL = pytest.importorskip("PIL.Image")
    img = PIL.open(io.BytesIO(png))
    img.load()
    assert img.size == (400, 600)  # first page (200 x 300 pt) at 2x


def test_aimlapi_end_to_end_with_retry(client, oai):
    oai.replies += [chat_response("not json"), chat_response(json.dumps({"purchases": [row()]}))]
    r = post(client, PNG)
    assert r.status_code == 200, r.text
    resp = ExtractResponse.model_validate(r.json())
    assert resp.model == "anthropic/claude-haiku-5-5" and len(oai.sent) == 2


@pytest.mark.parametrize("reply", [
    chat_response(None, finish_reason="length"),
    chat_response(None, finish_reason="content_filter"),
    chat_response(None, refusal="I can't help with that."),
    chat_response(""),
    chat_response(json.dumps({"purchases": [{"litres": 5}]})),
    SimpleNamespace(choices=[]),
])
def test_aimlapi_unusable_replies(oai, reply):
    oai.replies.append(reply)
    with pytest.raises(ex.ModelOutputError):
        ex.call_model("image/png", PNG)


def test_aimlapi_reply_in_a_code_fence_is_accepted(oai):
    oai.replies.append(chat_response("```json\n" + json.dumps({"purchases": [row()]}) + "\n```"))
    out, _ = ex.call_model("image/png", PNG)
    assert out.purchases[0].amount_paid_naira == 175000


# --- backend/.env loading ------------------------------------------------------------------


def test_dotenv_loads_without_overriding(monkeypatch, tmp_path):
    from app import localenv

    env = tmp_path / ".env"
    env.write_text("WATTSCORE_TEST_A=from-file\nWATTSCORE_TEST_B=from-file\n")
    monkeypatch.delenv("WATTSCORE_SKIP_DOTENV")
    monkeypatch.delenv("WATTSCORE_TEST_A", raising=False)
    monkeypatch.setenv("WATTSCORE_TEST_B", "already-set")
    assert localenv.load(env)
    assert os.environ["WATTSCORE_TEST_A"] == "from-file"
    assert os.environ["WATTSCORE_TEST_B"] == "already-set"
    monkeypatch.delenv("WATTSCORE_TEST_A")


def test_dotenv_is_skipped_in_tests(tmp_path):
    from app import localenv

    env = tmp_path / ".env"
    env.write_text("WATTSCORE_TEST_C=x\n")
    assert not localenv.load(env) and "WATTSCORE_TEST_C" not in os.environ


def test_backend_env_file_is_gitignored():
    import subprocess

    root = Path(__file__).resolve().parents[2]
    r = subprocess.run(["git", "check-ignore", "-q", "backend/.env"], cwd=root)
    if r.returncode == 128:
        pytest.skip("not a git checkout")
    assert r.returncode == 0
