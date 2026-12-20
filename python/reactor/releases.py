"""Installed release identity and stable GitHub release discovery."""

from __future__ import annotations

import json
import re
from importlib.metadata import PackageNotFoundError, version
from urllib.request import Request, urlopen

from reactor.paths import resource_path

RELEASES_URL = "https://github.com/visakotipavankumar047/reactor/releases/latest"
RELEASE_API = "https://api.github.com/repos/visakotipavankumar047/reactor/releases/latest"


def installed_version() -> str:
    bundled = resource_path("release_version.txt")
    if bundled.is_file():
        return bundled.read_text(encoding="utf-8").strip()
    try:
        return version("reactor")
    except PackageNotFoundError:
        return "0.1.0"


def _stable_version(tag: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", tag)
    return tuple(int(part) for part in match.groups()) if match else None


def latest_update() -> str | None:
    request = Request(RELEASE_API, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "REACTOR-desktop",
    })
    with urlopen(request, timeout=8) as response:
        release = json.load(response)
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = release["tag_name"]
    current, latest = _stable_version(installed_version()), _stable_version(tag)
    if current is None or latest is None:
        return None
    return tag if latest > current else None
