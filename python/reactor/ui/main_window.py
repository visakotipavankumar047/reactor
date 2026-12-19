"""Main native desktop window with collapsible animated navigation rail."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from reactor.paths import resource_path
from reactor.ui.beaker_lab import BeakerLabPage
from reactor.ui.pages_core import ChemicalExplorerPage, DashboardPage, MoleculeViewerPage
from reactor.ui.pages_science import (
    HistoryPage,
    ModelEvaluationPage,
    PredictionsPage,
    ScientificCalculatorPage,
)
from reactor.workers import WorkerSignals

LOGO_PATH = resource_path("assets", "logo.png")
ICON_PATH = resource_path("assets", "icon.png")

NAV_EXPANDED_W = 228
NAV_COLLAPSED_W = 64

NAV_ITEMS = [
    ("Dashboard", "D"),
    ("Chemical Explorer", "C"),
    ("3D Viewer", "3D"),
    ("Calculator", "Σ"),
    ("Beaker && Fuel Lab", "F"),
    ("AI Predictions", "AI"),
    ("Model Eval", "M"),
    ("History", "H"),
]


class MainWindow(QMainWindow):
    def __init__(self, ui_font: str, mono_font: str) -> None:
        super().__init__()
        self.setWindowTitle("REACTOR — Chemical Engineering Research Workbench")
        self.resize(1340, 840)
        self.setMinimumSize(1024, 680)
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self._keepalive: set[WorkerSignals] = set()
        self._nav_expanded = True
        self._nav_buttons: list[QPushButton] = []
        self._nav_anim: QParallelAnimationGroup | None = None
        self._fade_anim: QPropertyAnimation | None = None

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)

        # Collapsible navigation rail
        self._rail = QFrame()
        self._rail.setObjectName("NavRail")
        self._rail.setMinimumWidth(NAV_EXPANDED_W)
        self._rail.setMaximumWidth(NAV_EXPANDED_W)
        rail_lay = QVBoxLayout(self._rail)
        rail_lay.setContentsMargins(10, 14, 10, 14)
        rail_lay.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 2, 4, 12)
        self._brand_label = QLabel()
        self._brand_label.setStyleSheet("background: transparent;")
        self._logo_pm = QPixmap(str(LOGO_PATH)).scaledToHeight(28, Qt.TransformationMode.SmoothTransformation) if LOGO_PATH.exists() else None
        self._icon_pm = QPixmap(str(ICON_PATH)).scaledToHeight(28, Qt.TransformationMode.SmoothTransformation) if ICON_PATH.exists() else None
        self._update_brand_pixmap()
        brand_row.addWidget(self._brand_label)
        brand_row.addStretch(1)
        rail_lay.addLayout(brand_row)

        for idx, (label, short) in enumerate(NAV_ITEMS):
            btn = QPushButton(f"  {short}   {label}")
            btn.setObjectName("NavButton")
            btn.setProperty("active", idx == 0)
            btn.setToolTip(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self.navigate_to(i))
            rail_lay.addWidget(btn)
            self._nav_buttons.append(btn)

        rail_lay.addStretch(1)
        self._toggle_btn = QPushButton("«  Collapse")
        self._toggle_btn.clicked.connect(self._toggle_rail)
        rail_lay.addWidget(self._toggle_btn)
        root.addWidget(self._rail)

        # Main stacked workspace
        self._stack = QStackedWidget()
        self._stack_opacity = QGraphicsOpacityEffect(self._stack)
        self._stack_opacity.setOpacity(1.0)
        self._stack.setGraphicsEffect(self._stack_opacity)

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        status_bar.showMessage(f"Ready · UI: {ui_font} · Mono: {mono_font} · Rust core loaded")

        self._dashboard = DashboardPage(self.navigate_to)
        self._explorer = ChemicalExplorerPage(
            keepalive=self._keepalive,
            on_open_3d=self._open_in_3d,
            on_predict=self._open_in_predictions,
            on_recorded=self._on_history_changed,
            on_status=self._set_status,
        )
        self._viewer = MoleculeViewerPage(keepalive=self._keepalive, on_status=self._set_status)
        self._calc = ScientificCalculatorPage(
            keepalive=self._keepalive,
            on_recorded=self._on_history_changed,
            on_status=self._set_status,
        )
        self._beaker_lab = BeakerLabPage(
            keepalive=self._keepalive,
            on_recorded=self._on_history_changed,
            on_status=self._set_status,
        )
        self._predictions = PredictionsPage(
            keepalive=self._keepalive,
            on_recorded=self._on_history_changed,
            on_status=self._set_status,
        )
        self._eval = ModelEvaluationPage(keepalive=self._keepalive, on_status=self._set_status)
        self._history = HistoryPage(on_changed=self._dashboard.refresh)

        for page in (
            self._dashboard,
            self._explorer,
            self._viewer,
            self._calc,
            self._beaker_lab,
            self._predictions,
            self._eval,
            self._history,
        ):
            self._stack.addWidget(page)

        root.addWidget(self._stack, stretch=1)

    def _set_status(self, message: str) -> None:
        self.statusBar().showMessage(message)

    def _on_history_changed(self) -> None:
        self._dashboard.refresh()
        self._history.refresh()

    def _open_in_3d(self, smiles: str) -> None:
        self.navigate_to(2)
        self._viewer.load_smiles(smiles)

    def _open_in_predictions(self, smiles: str) -> None:
        self.navigate_to(5)
        self._predictions.predict_smiles(smiles)

    def navigate_to(self, index: int) -> None:
        if index == 2:
            self._viewer.ensure_initialized()
        elif index == 6:
            self._eval.ensure_plots_loaded()
        elif index == 0:
            self._dashboard.refresh()
        elif index == 7:
            self._history.refresh()

        self._stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Short, crisp fade transition across screens.
        anim = QPropertyAnimation(self._stack_opacity, b"opacity", self)
        anim.setDuration(140)
        anim.setStartValue(0.65)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim = anim
        anim.start()

    def _update_brand_pixmap(self) -> None:
        pm = self._logo_pm if self._nav_expanded else self._icon_pm
        if pm is not None:
            self._brand_label.setPixmap(pm)
        else:
            self._brand_label.setText("REACTOR" if self._nav_expanded else "R")

    def _toggle_rail(self) -> None:
        self._nav_expanded = not self._nav_expanded
        target = NAV_EXPANDED_W if self._nav_expanded else NAV_COLLAPSED_W
        start = self._rail.width()

        for (label, short), btn in zip(NAV_ITEMS, self._nav_buttons):
            btn.setText(f"  {short}   {label}" if self._nav_expanded else f" {short}")
        self._toggle_btn.setText("«  Collapse" if self._nav_expanded else "»")
        self._update_brand_pixmap()

        a_min = QPropertyAnimation(self._rail, b"minimumWidth", self)
        a_max = QPropertyAnimation(self._rail, b"maximumWidth", self)
        for a in (a_min, a_max):
            a.setDuration(180)
            a.setStartValue(start)
            a.setEndValue(target)
            a.setEasingCurve(QEasingCurve.Type.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(a_min)
        group.addAnimation(a_max)
        self._nav_anim = group
        group.start()
