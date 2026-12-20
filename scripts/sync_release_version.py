"""Stamp a stable GitHub release tag into the package and launcher manifests."""

from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ref = os.environ.get("GITHUB_REF", "")
    if not ref.startswith("refs/tags/"):
        return
    tag = ref.removeprefix("refs/tags/")
    if not re.fullmatch(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", tag):
        raise SystemExit("Release tag must be vMAJOR.MINOR.PATCH")
    version = tag[1:]
    for directory, package in ((ROOT, "reactor"), (ROOT / "rune-ui", "reactor-rune")):
        manifest = directory / "Cargo.toml"
        text = manifest.read_text(encoding="utf-8")
        text, count = re.subn(r'(?m)^version = "[^"]+"$', f'version = "{version}"', text, count=1)
        if count != 1:
            raise SystemExit(f"No package version in {manifest}")
        manifest.write_text(text, encoding="utf-8")
        lock = directory / "Cargo.lock"
        if lock.exists():
            text = lock.read_text(encoding="utf-8")
            text, count = re.subn(
                rf'(?m)(^name = "{re.escape(package)}"\nversion = )"[^"]+"',
                rf'\g<1>"{version}"', text, count=1,
            )
            if count != 1:
                raise SystemExit(f"No package version in {lock}")
            lock.write_text(text, encoding="utf-8")
    print(f"Building REACTOR {version} from {tag}")


if __name__ == "__main__":
    main()
