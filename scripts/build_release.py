"""Cross-platform PyInstaller release builder for REACTOR (macOS .dmg, Windows .zip)."""

from __future__ import annotations

import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP_NAME = "REACTOR"


def _add_data(src: Path, dest: str) -> str:
    sep = ";" if sys.platform == "win32" else ":"
    return f"{src}{sep}{dest}"


def _arch_label() -> str:
    machine = platform.machine().lower()
    if machine in ("arm64", "aarch64"):
        return "arm64"
    if machine in ("x86_64", "amd64"):
        return "x64"
    return machine


def main() -> int:
    DIST.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)

    version = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
    version_file = BUILD / "release_version.txt"
    version_file.write_text(version + "\n", encoding="utf-8")
    rune_target = ROOT / "target" / "rune-ui"
    subprocess.run(
        ["cargo", "build", "--release", "--locked", "--manifest-path", str(ROOT / "rune-ui" / "Cargo.toml"),
         "--target-dir", str(rune_target)],
        cwd=ROOT, check=True,
    )
    rune_exe = rune_target / "release" / ("reactor-rune.exe" if sys.platform == "win32" else "reactor-rune")

    icon = ROOT / "assets" / ("icon.ico" if sys.platform == "win32" else "icon.icns")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--specpath",
        str(BUILD),
        "--name",
        APP_NAME,
        "--icon",
        str(icon),
        "--add-data",
        _add_data(version_file, "."),
        "--add-binary",
        _add_data(rune_exe, "rune-ui"),
        "--add-data",
        _add_data(ROOT / "assets", "assets"),
        "--add-data",
        _add_data(ROOT / "models", "models"),
        "--add-data",
        _add_data(ROOT / "data" / "esol", "data/esol"),
        "--add-data",
        _add_data(ROOT / "tests" / "fixtures", "tests/fixtures"),
        "--collect-submodules",
        "reactor",
        "--collect-data",
        "pyvista",
        "--collect-binaries",
        "rdkit",
        "--collect-data",
        "rdkit",
        "--hidden-import",
        "vtkmodules.all",
        "--hidden-import",
        "pyvistaqt",
        "--hidden-import",
        "pyqtgraph",
        "--hidden-import",
        "sklearn.ensemble._forest",
        "--hidden-import",
        "sklearn.dummy",
        "--exclude-module",
        "torch",
        "--exclude-module",
        "pytest",
    ]
    if sys.platform == "darwin":
        cmd += ["--osx-bundle-identifier", "io.reactor.workbench"]
    if sys.platform == "win32":
        numeric = tuple(int(value) for value in version.split(".")) + (0,)
        version_resource = BUILD / "windows_version.txt"
        version_resource.write_text(
            f"VSVersionInfo(ffi=FixedFileInfo(filevers={numeric!r}, prodvers={numeric!r}, "
            "mask=0x3f, flags=0, OS=0x40004, fileType=0x1, subtype=0, date=(0, 0)), "
            "kids=[StringFileInfo([StringTable('040904B0', ["
            f"StringStruct('FileVersion', '{version}'), StringStruct('ProductVersion', '{version}'), "
            "StringStruct('ProductName', 'REACTOR')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])",
            encoding="utf-8",
        )
        cmd += ["--version-file", str(version_resource)]
    cmd.append(str(ROOT / "scripts" / "launcher.py"))

    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)

    arch = _arch_label()
    if sys.platform == "darwin":
        app_path = DIST / f"{APP_NAME}.app"
        plist = app_path / "Contents" / "Info.plist"
        with plist.open("rb") as source:
            metadata = plistlib.load(source)
        metadata["CFBundleShortVersionString"] = version
        metadata["CFBundleVersion"] = version
        with plist.open("wb") as destination:
            plistlib.dump(metadata, destination)
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app_path)], check=True)
        dmg_path = DIST / f"{APP_NAME}-macOS-{arch}-{version}.dmg"
        if dmg_path.exists():
            dmg_path.unlink()
        staging = BUILD / "dmg_staging"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        shutil.copytree(app_path, staging / f"{APP_NAME}.app", symlinks=True)
        os.symlink("/Applications", staging / "Applications")
        subprocess.run(
            [
                "hdiutil",
                "create",
                "-volname",
                APP_NAME,
                "-srcfolder",
                str(staging),
                "-ov",
                "-format",
                "UDZO",
                str(dmg_path),
            ],
            check=True,
        )
        print(f"Built macOS release: {dmg_path}")
    elif sys.platform == "win32":
        folder = DIST / APP_NAME
        archive_base = DIST / f"{APP_NAME}-Windows-{arch}-{version}"
        zip_path = shutil.make_archive(str(archive_base), "zip", root_dir=DIST, base_dir=APP_NAME)
        print(f"Built Windows release: {zip_path} (from {folder})")
    else:
        archive_base = DIST / f"{APP_NAME}-Linux-{arch}-{version}"
        tar_path = shutil.make_archive(str(archive_base), "gztar", root_dir=DIST, base_dir=APP_NAME)
        print(f"Built Linux release: {tar_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
