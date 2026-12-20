"""Native Rune launch workspace and Qt scientific instruments."""

from __future__ import annotations

import os
import subprocess
import sys

from reactor.paths import resource_path
from reactor.releases import installed_version

os.environ.setdefault("QT_API", "pyside6")

ICON_PATH = resource_path("assets", "icon.png")


def _select_workspace() -> int | None:
    """Run the native Rune launcher before initializing Qt or VTK."""
    name = "reactor-rune.exe" if sys.platform == "win32" else "reactor-rune"
    if getattr(sys, "frozen", False):
        binary = resource_path("rune-ui", name)
    else:
        root = resource_path()
        binary = root / "target" / "rune-ui" / "release" / name
        if (root / "rune-ui" / "Cargo.toml").is_file():
            subprocess.run(
                ["cargo", "build", "--release", "--locked", "--manifest-path", str(root / "rune-ui" / "Cargo.toml"),
                 "--target-dir", str(root / "target" / "rune-ui")],
                cwd=root, check=True,
            )

    result = subprocess.run([str(binary)], env={**os.environ, "REACTOR_VERSION": installed_version()})
    if result.returncode == 0:
        return None
    if 20 <= result.returncode <= 27:
        return result.returncode - 20
    raise RuntimeError(f"Rune workspace exited with code {result.returncode}")


def main() -> int:
    launcher_failure: str | None = None
    # A direct instrument launch is useful for existing command-line workflows.
    if "--workspace" in sys.argv:
        at = sys.argv.index("--workspace")
        try:
            page = int(sys.argv[at + 1])
        except (IndexError, ValueError):
            raise SystemExit("--workspace requires a page number from 0 to 7")
        if not 0 <= page <= 7:
            raise SystemExit("--workspace requires a page number from 0 to 7")
        del sys.argv[at:at + 2]
    else:
        try:
            page = _select_workspace()
        except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
            launcher_failure = f"Rune launcher unavailable: {exc}"
            print(launcher_failure, file=sys.stderr)
            page = 0
        if page is None:
            return 0

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from reactor.ui.main_window import MainWindow
    from reactor.ui.theme import apply_theme

    app = QApplication(sys.argv)
    app.setApplicationName("REACTOR")
    app.setApplicationVersion(installed_version())
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    ui_font, mono_font = apply_theme(app)
    window = MainWindow(ui_font=ui_font, mono_font=mono_font)
    window.show()
    if page != 0:
        window.navigate_to(page)
    if launcher_failure:
        window.statusBar().showMessage(launcher_failure, 15000)
    return app.exec()
