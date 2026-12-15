"""Filesystem paths that also work inside a frozen (PyInstaller) bundle."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def repo_root() -> Path:
    """Root containing ``examples/`` and ``frontend/dist/``.

    ``RTLV_REPO_ROOT`` overrides it; a frozen desktop bundle sets that variable
    to PyInstaller's ``_MEIPASS`` directory.
    """
    override = os.getenv("RTLV_REPO_ROOT")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[3]


def frontend_dist() -> Path | None:
    """Built frontend directory, or ``None`` when it has not been built."""
    override = os.getenv("RTLV_FRONTEND_DIST")
    candidate = Path(override) if override else repo_root() / "frontend" / "dist"
    if (candidate / "index.html").is_file():
        return candidate
    return None
