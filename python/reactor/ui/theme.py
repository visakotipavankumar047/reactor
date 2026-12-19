"""Scientific Graphite dark theme and typography for REACTOR."""

from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

BG_BASE = "#090B10"
BG_PANEL = "#12151C"
BG_ELEVATED = "#1B2029"
BG_HOVER = "#232A36"
BORDER = "#252C38"
TEXT_PRIMARY = "#E8EDF5"
TEXT_MUTED = "#8B97AB"
ACCENT_CYAN = "#5BC8FF"
ACCENT_VIOLET = "#A78BFA"
STATUS_SUCCESS = "#34D399"
STATUS_WARNING = "#FBBF24"
STATUS_DANGER = "#F87171"

UI_FONT_FAMILY = "SF Pro Display"
MONO_FONT_FAMILY = "Menlo"


def resolve_fonts() -> tuple[str, str]:
    """Prefer Geist and JetBrains Mono when installed locally; fall back cleanly otherwise."""
    families = set(QFontDatabase.families())
    ui_font = next((f for f in ("Geist", "Geist Sans", "SF Pro Display", "Helvetica Neue") if f in families), "")
    mono_font = next((f for f in ("JetBrains Mono", "SF Mono", "Menlo", "Courier New") if f in families), "monospace")
    return ui_font or "Sans Serif", mono_font


def make_mono_font(point_size: int = 12) -> QFont:
    font = QFont(MONO_FONT_FAMILY, point_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def build_stylesheet(ui_font: str, mono_font: str) -> str:
    return f"""
    QWidget {{
        background-color: {BG_BASE};
        color: {TEXT_PRIMARY};
        font-family: "{ui_font}";
        font-size: 13px;
    }}
    QMainWindow {{
        background-color: {BG_BASE};
    }}
    QLabel {{
        background-color: transparent;
    }}
    QFrame#NavRail {{
        background-color: {BG_PANEL};
        border-right: 1px solid {BORDER};
    }}
    QPushButton#NavButton {{
        background-color: transparent;
        color: {TEXT_MUTED};
        border: none;
        border-left: 3px solid transparent;
        border-radius: 6px;
        text-align: left;
        padding: 10px 12px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#NavButton:hover {{
        background-color: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
    }}
    QPushButton#NavButton[active="true"] {{
        background-color: #132230;
        color: {ACCENT_CYAN};
        border-left: 3px solid {ACCENT_CYAN};
        font-weight: 600;
    }}
    QFrame#Card {{
        background-color: {BG_PANEL};
        border: 1px solid {BORDER};
        border-radius: 10px;
    }}
    QFrame#Inspector {{
        background-color: {BG_PANEL};
        border: 1px solid {BORDER};
        border-radius: 10px;
    }}
    QFrame#ElevatedCard {{
        background-color: {BG_ELEVATED};
        border: 1px solid {BORDER};
        border-radius: 8px;
    }}
    QLabel#PageTitle {{
        font-size: 22px;
        font-weight: 700;
        color: {TEXT_PRIMARY};
        background: transparent;
    }}
    QLabel#PageSubtitle {{
        font-size: 12px;
        color: {TEXT_MUTED};
        background: transparent;
    }}
    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
        background: transparent;
    }}
    QLabel#Muted {{
        color: {TEXT_MUTED};
        background: transparent;
    }}
    QLabel#MetricValue {{
        font-family: "{mono_font}";
        font-size: 22px;
        font-weight: 700;
        color: {TEXT_PRIMARY};
        background: transparent;
    }}
    QLabel#Mono {{
        font-family: "{mono_font}";
        background: transparent;
    }}
    QLabel#BadgeCyan {{
        background-color: #0F2A3A;
        color: {ACCENT_CYAN};
        border: 1px solid #1E4D66;
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeViolet {{
        background-color: #241A3B;
        color: {ACCENT_VIOLET};
        border: 1px solid #43306B;
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeSuccess {{
        background-color: #0F2E24;
        color: {STATUS_SUCCESS};
        border: 1px solid #1C5944;
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeWarning {{
        background-color: #33260C;
        color: {STATUS_WARNING};
        border: 1px solid #664C18;
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeDanger {{
        background-color: #351518;
        color: {STATUS_DANGER};
        border: 1px solid #69282E;
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLineEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit {{
        background-color: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 6px;
        padding: 6px 10px;
        selection-background-color: {ACCENT_CYAN};
        selection-color: {BG_BASE};
    }}
    QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border: 1px solid {ACCENT_CYAN};
    }}
    QPlainTextEdit {{
        font-family: "{mono_font}";
        font-size: 12px;
    }}
    QPushButton {{
        background-color: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 6px;
        padding: 7px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {BG_HOVER};
        border-color: #394456;
    }}
    QPushButton#PrimaryButton {{
        background-color: {ACCENT_CYAN};
        color: {BG_BASE};
        border: none;
        font-weight: 700;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: #7AD4FF;
    }}
    QPushButton#VioletButton {{
        background-color: {ACCENT_VIOLET};
        color: {BG_BASE};
        border: none;
        font-weight: 700;
    }}
    QPushButton#VioletButton:hover {{
        background-color: #BCA6FC;
    }}
    QTableWidget {{
        background-color: {BG_ELEVATED};
        alternate-background-color: #161B23;
        gridline-color: {BORDER};
        border: 1px solid {BORDER};
        border-radius: 6px;
        font-family: "{mono_font}";
        font-size: 12px;
    }}
    QTableWidget::item:selected {{
        background-color: #132A3A;
        color: {ACCENT_CYAN};
    }}
    QHeaderView::section {{
        background-color: {BG_PANEL};
        color: {TEXT_MUTED};
        border: none;
        border-bottom: 1px solid {BORDER};
        border-right: 1px solid {BORDER};
        padding: 6px 8px;
        font-family: "{ui_font}";
        font-size: 11px;
        font-weight: 600;
    }}
    QTabWidget::pane {{
        border: 1px solid {BORDER};
        border-radius: 8px;
        background-color: {BG_PANEL};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {TEXT_MUTED};
        padding: 8px 16px;
        border-bottom: 2px solid transparent;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: {ACCENT_CYAN};
        border-bottom: 2px solid {ACCENT_CYAN};
    }}
    QSplitter::handle {{
        background-color: {BORDER};
    }}
    QStatusBar {{
        background-color: {BG_PANEL};
        color: {TEXT_MUTED};
        border-top: 1px solid {BORDER};
        font-size: 11px;
    }}
    QScrollBar:vertical {{
        background: {BG_BASE};
        width: 10px;
    }}
    QScrollBar::handle:vertical {{
        background: {BG_HOVER};
        border-radius: 5px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    """


def apply_theme(app: QApplication) -> tuple[str, str]:
    global UI_FONT_FAMILY, MONO_FONT_FAMILY
    UI_FONT_FAMILY, MONO_FONT_FAMILY = resolve_fonts()
    app.setFont(QFont(UI_FONT_FAMILY, 13))
    app.setStyleSheet(build_stylesheet(UI_FONT_FAMILY, MONO_FONT_FAMILY))
    return UI_FONT_FAMILY, MONO_FONT_FAMILY
