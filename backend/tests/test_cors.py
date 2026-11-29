import re

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.cors import allowed_origins, origin_regex


def client_for(env):
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins(env),
        allow_origin_regex=origin_regex(env),
        allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )
    app.get("/health")(lambda: {"ok": True})
    return TestClient(app)


def allowed(client, origin):
    r = client.get("/health", headers={"Origin": origin})
    return r.headers.get("access-control-allow-origin") == origin


def test_localhost_is_always_allowed():
    c = client_for({"ALLOWED_ORIGINS": "https://wattscore.vercel.app"})
    assert allowed(c, "http://localhost:3000")
    assert allowed(c, "https://wattscore.vercel.app")
    assert not allowed(c, "https://evil.example")


def test_allowed_origins_trims_and_dedupes():
    env = {"ALLOWED_ORIGINS": " https://a.vercel.app/ , http://localhost:3000,,"}
    assert allowed_origins(env) == ["http://localhost:3000", "http://127.0.0.1:3000", "https://a.vercel.app"]


@pytest.mark.parametrize("origin, ok", [
    ("https://wattscore.vercel.app", True),
    ("https://wattscore-abc123-samuels-team.vercel.app", True),
    ("https://wattscore-git-main-samuels-team.vercel.app", True),
    ("https://wattscorex.vercel.app", False),
    ("https://wattscore.vercel.app.evil.example", False),
    ("http://wattscore-abc.vercel.app", False),
    ("https://other-wattscore-abc.vercel.app", False),
])
def test_vercel_preview_regex(origin, ok):
    c = client_for({"VERCEL_PROJECT_NAME": "wattscore"})
    assert allowed(c, origin) is ok


def test_team_slug_narrows_previews():
    regex = re.compile(origin_regex({"VERCEL_PROJECT_NAME": "wattscore", "VERCEL_TEAM_SLUG": "samuels-team"}))
    assert regex.fullmatch("https://wattscore-abc123-samuels-team.vercel.app")
    assert regex.fullmatch("https://wattscore.vercel.app")
    assert not regex.fullmatch("https://wattscore-abc123-someone-else.vercel.app")


def test_no_project_means_no_regex():
    assert origin_regex({}) is None


def test_bad_project_name_is_rejected():
    with pytest.raises(ValueError):
        origin_regex({"VERCEL_PROJECT_NAME": "watt.*"})
