"""Resource path resolver supporting source checkouts and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def bundle_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]


def resource_path(*parts: str) -> Path:
    return bundle_root().joinpath(*parts)
