"""Shared scientific graphite and teal instrument theme for REACTOR."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from reactor.paths import resource_path

BG_BASE = "#10171C"
BG_PANEL = "#182228"
BG_ELEVATED = "#202D33"
BG_HOVER = "#2C3C43"
BORDER = "#34434B"
TEXT_PRIMARY = "#EDF4F5"
TEXT_MUTED = "#99AFB8"
ACCENT_CYAN = "#74DDCD"
ACCENT_VIOLET = "#AFA3E8"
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
    arrow_path = resource_path("assets", "chevron-down.png").as_posix()
    return f"""
    QWidget {{
        color: {TEXT_PRIMARY};
        font-family: "{ui_font}";
        font-size: 13px;
    }}
    QMainWindow, QStackedWidget {{
        background-color: {BG_BASE};
    }}
    QToolTip {{
        background: #27363D;
        color: {TEXT_PRIMARY};
        border: 1px solid #536970;
        padding: 7px 10px;
        border-radius: 6px;
    }}
    QLabel {{
        background-color: transparent;
    }}
    QFrame#NavRail {{
        background-color: #121B20;
        border-right: 1px solid #28373D;
    }}
    QLabel#BrandName {{
        color: #F2F8F8;
        font-size: 17px;
        font-weight: 700;
    }}
    QFrame#NavIndicator {{
        background-color: {ACCENT_CYAN};
        border: none;
        border-radius: 1px;
    }}
    QFrame#NavFooter {{
        background-color: transparent;
        border-top: 1px solid {BORDER};
    }}
    QLabel#NavVersion {{
        color: {TEXT_MUTED};
        padding: 0px 6px;
        font-size: 11px;
        font-family: "{mono_font}";
    }}
    QPushButton#NavButton {{
        background: transparent;
        color: {TEXT_MUTED};
        border: 1px solid transparent;
        border-left: 2px solid transparent;
        border-radius: 8px;
        text-align: left;
        padding: 0 10px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#NavButton[compact="true"] {{
        text-align: center;
        padding: 0;
    }}
    QPushButton#NavButton:hover {{
        background: #202D33;
        color: {TEXT_PRIMARY};
    }}
    QPushButton#NavButton[active="true"] {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #254343,stop:1 #1B2F33);
        border: 1px solid #304D4E;
        border-left: 2px solid transparent;
        color: {ACCENT_CYAN};
        font-weight: 600;
    }}
    QPushButton#NavButton:focus {{
        border: 1px solid {ACCENT_CYAN};
        border-left: 2px solid {ACCENT_CYAN};
    }}
    QPushButton#RailToggle {{
        background: transparent;
        border: 1px solid {BORDER};
        color: {TEXT_MUTED};
        border-radius: 8px;
        padding: 7px;
        min-height: 15px;
    }}
    QPushButton#RailToggle:hover {{
        background: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
        border-color: #536970;
    }}
    QFrame#Card {{
        background-color: {BG_PANEL};
        border: 1px solid {BORDER};
        border-radius: 14px;
    }}
    QFrame#Inspector {{
        background-color: {BG_PANEL};
        border: 1px solid {BORDER};
        border-radius: 10px;
    }}
    QFrame#ElevatedCard {{
        background-color: {BG_ELEVATED};
        border: 1px solid {BORDER};
        border-radius: 10px;
    }}
    QLabel#PageTitle {{
        font-size: 27px;
        font-weight: 650;
        color: {TEXT_PRIMARY};
        background: transparent;
    }}
    QLabel#PageSubtitle {{
        font-size: 13px;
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
        background-color: #173639;
        color: {ACCENT_CYAN};
        border: 1px solid #406C6B;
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
        border-radius: 8px;
        padding: 8px 11px;
        min-height: 20px;
        selection-background-color: {ACCENT_CYAN};
        selection-color: {BG_BASE};
    }}
    QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border: 1px solid {ACCENT_CYAN};
    }}
    QComboBox {{
        padding-right: 34px;
    }}
    QComboBox:hover {{
        background-color: {BG_HOVER};
        border-color: #576D73;
    }}
    QComboBox:on {{
        border-color: {ACCENT_CYAN};
        background: #22343A;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 32px;
        border-left: 1px solid {BORDER};
        border-top-right-radius: 8px;
        border-bottom-right-radius: 8px;
        background: transparent;
    }}
    QComboBox::down-arrow {{
        image: url("{arrow_path}");
        width: 16px;
        height: 16px;
    }}
    QComboBox QAbstractItemView {{
        background-color: #1C2A30;
        color: {TEXT_PRIMARY};
        border: 1px solid #42565E;
        border-radius: 9px;
        padding: 5px;
        outline: none;
        selection-background-color: #305453;
        selection-color: #F0FAF7;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 29px;
        padding: 5px 9px;
        border-radius: 5px;
    }}
    QComboBox QAbstractItemView::item:hover {{
        background: #2B4145;
    }}
    QComboBox QAbstractItemView::item:selected {{
        background: #305453;
        color: #E7FFF9;
    }}
    QComboBox:disabled, QLineEdit:disabled, QDoubleSpinBox:disabled {{
        background: #172126;
        color: #778B91;
        border-color: #29383E;
    }}
    QPlainTextEdit {{
        font-family: "{mono_font}";
        font-size: 12px;
    }}
    QPushButton {{
        background-color: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 8px;
        padding: 8px 14px;
        min-height: 18px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {BG_HOVER};
        border-color: #587078;
    }}
    QPushButton:focus {{
        border: 1px solid {ACCENT_CYAN};
    }}
    QPushButton:pressed {{
        background-color: #17272C;
        border-color: #60797E;
    }}
    QPushButton:disabled {{
        background-color: {BG_PANEL};
        color: #72838A;
        border: 1px solid {BORDER};
    }}
    QPushButton#PrimaryButton {{
        background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #A2EDD9,stop:1 #67CDBB);
        color: #132B2D;
        border: 1px solid #8BDECD;
        font-weight: 650;
    }}
    QPushButton#PrimaryButton:disabled {{
        background-color: #2A4648;
        color: #A2B7B7;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: #AEF4E4;
    }}
    QPushButton#PrimaryButton:pressed, QPushButton#PrimaryButton:checked {{
        background: #315B54;
        color: #E5FCF5;
        border: 1px solid #79CABB;
    }}
    QPushButton#PrimaryButton:focus {{
        border: 1px solid #F1FFFB;
    }}
    QPushButton#VioletButton {{
        background-color: {ACCENT_VIOLET};
        color: {BG_BASE};
        border: none;
        font-weight: 700;
    }}
    QPushButton#VioletButton:hover {{
        background-color: #C7BDF2;
    }}
    QTableWidget {{
        background-color: {BG_ELEVATED};
        alternate-background-color: #18232A;
        gridline-color: #29383F;
        border: 1px solid {BORDER};
        border-radius: 8px;
        font-family: "{mono_font}";
        font-size: 12px;
    }}
    QTableWidget::item {{
        padding: 4px 7px;
    }}
    QTableWidget::item:selected {{
        background-color: #244344;
        color: {ACCENT_CYAN};
    }}
    QHeaderView::section {{
        background-color: {BG_PANEL};
        color: {TEXT_MUTED};
        border: none;
        border-bottom: 1px solid {BORDER};
        border-right: 1px solid #26353C;
        padding: 7px 9px;
        font-family: "{ui_font}";
        font-size: 11px;
        font-weight: 600;
    }}
    QTabWidget::pane {{
        border: 1px solid {BORDER};
        border-radius: 9px;
        background-color: {BG_PANEL};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: #141E23;
        color: {TEXT_MUTED};
        padding: 8px 11px;
        margin-right: 3px;
        border: 1px solid transparent;
        border-radius: 6px;
        font-weight: 500;
    }}
    QTabBar::tab:hover {{
        background: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
    }}
    QTabBar::tab:selected {{
        color: {ACCENT_CYAN};
        background: #25403F;
        border: 1px solid #365552;
        font-weight: 600;
    }}
    QProgressBar {{
        border: none;
        background: #26373D;
        border-radius: 3px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background: {ACCENT_CYAN};
        border-radius: 3px;
    }}
    QSplitter::handle {{
        background-color: {BG_BASE};
        width: 8px;
        height: 8px;
    }}
    QSplitter::handle:hover {{
        background-color: {BORDER};
    }}
    QLabel#NavSection {{
        color: #738D96;
        font-size: 10px;
        font-weight: 650;
        padding: 8px 9px 3px;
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
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, BG_BASE),
        (QPalette.ColorRole.WindowText, TEXT_PRIMARY),
        (QPalette.ColorRole.Base, BG_PANEL),
        (QPalette.ColorRole.AlternateBase, BG_ELEVATED),
        (QPalette.ColorRole.Text, TEXT_PRIMARY),
        (QPalette.ColorRole.Button, BG_ELEVATED),
        (QPalette.ColorRole.ButtonText, TEXT_PRIMARY),
        (QPalette.ColorRole.Highlight, "#315B54"),
        (QPalette.ColorRole.HighlightedText, "#E9FFF7"),
        (QPalette.ColorRole.Link, ACCENT_CYAN),
        (QPalette.ColorRole.ToolTipBase, BG_ELEVATED),
        (QPalette.ColorRole.ToolTipText, TEXT_PRIMARY),
    ):
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#72838A"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#72838A"))
    app.setPalette(palette)
    app.setFont(QFont(UI_FONT_FAMILY, 13))
    app.setStyleSheet(build_stylesheet(UI_FONT_FAMILY, MONO_FONT_FAMILY))
    return UI_FONT_FAMILY, MONO_FONT_FAMILY
