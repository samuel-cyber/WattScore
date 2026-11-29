"""CORS settings from the environment.

- localhost:3000 is always allowed (local development).
- ALLOWED_ORIGINS: comma-separated exact origins, e.g. the production Vercel URL.
- VERCEL_PROJECT_NAME: also allow that project's Vercel URLs, i.e. production
  `https://<project>.vercel.app` and previews `https://<project>-<anything>.vercel.app`.
- VERCEL_TEAM_SLUG (optional): narrows previews to `https://<project>-<anything>-<team>.vercel.app`,
  so another Vercel account can't match by naming its project `<project>-something`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

LOCAL_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def allowed_origins(env: Mapping[str, str]) -> list[str]:
    extra = [o.strip().rstrip("/") for o in env.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    return list(dict.fromkeys([*LOCAL_ORIGINS, *extra]))


def origin_regex(env: Mapping[str, str]) -> str | None:
    project = env.get("VERCEL_PROJECT_NAME", "").strip().lower()
    if not project:
        return None
    team = env.get("VERCEL_TEAM_SLUG", "").strip().lower()
    for name, value in (("VERCEL_PROJECT_NAME", project), ("VERCEL_TEAM_SLUG", team)):
        if value and not _SLUG.match(value):
            raise ValueError(f"{name} must be lowercase letters, digits and hyphens")
    preview = rf"-[a-z0-9-]+-{re.escape(team)}" if team else r"-[a-z0-9-]+"
    return rf"https://{re.escape(project)}(?:{preview})?\.vercel\.app"
