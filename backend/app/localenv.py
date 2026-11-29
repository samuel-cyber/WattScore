"""Load backend/.env for local runs.

The file is gitignored and only exists on developer machines; on Render the variables
come from the dashboard and this does nothing. Values already in the environment win.
Tests set WATTSCORE_SKIP_DOTENV so a real key never reaches them.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load(path: Path = ENV_FILE) -> bool:
    """Load `path` into os.environ without overriding; True if a file was read."""
    if os.environ.get("WATTSCORE_SKIP_DOTENV"):
        return False
    return load_dotenv(path, override=False)
