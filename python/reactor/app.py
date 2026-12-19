"""Native desktop application bootstrap for REACTOR."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_API", "pyside6")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from reactor.ui.main_window import MainWindow
from reactor.ui.theme import apply_theme

ICON_PATH = Path(__file__).resolve().parents[2] / "assets" / "icon.png"


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("REACTOR")
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    ui_font, mono_font = apply_theme(app)
    window = MainWindow(ui_font=ui_font, mono_font=mono_font)
    window.show()
    return app.exec()
