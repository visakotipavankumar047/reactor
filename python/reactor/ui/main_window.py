"""Main native desktop window with collapsible animated navigation rail."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from reactor.paths import resource_path
from reactor.releases import RELEASES_URL, installed_version, latest_update
from reactor.ui import theme
from reactor.ui.beaker_lab import BeakerLabPage
from reactor.ui.navigation_icons import navigation_icon
from reactor.ui.page_transition import AnimatedStack
from reactor.ui.pages_core import ChemicalExplorerPage, DashboardPage, MoleculeViewerPage
from reactor.ui.pages_science import (
    HistoryPage,
    ModelEvaluationPage,
    PredictionsPage,
    ScientificCalculatorPage,
)
from reactor.workers import WorkerSignals, run_in_background

ICON_PATH = resource_path("assets", "icon.png")

NAV_EXPANDED_W = 234
NAV_COLLAPSED_W = 70

NAV_ITEMS = [
    ("Overview", "dashboard"),
    ("Chemical explorer", "explore"),
    ("Molecular 3D", "molecule"),
    ("Scientific calculator", "calculator"),
    ("Fuel testing lab", "fuel"),
    ("AI predictions", "prediction"),
    ("Model evaluation", "evaluation"),
    ("Run history", "history"),
]


class MainWindow(QMainWindow):
    def __init__(self, ui_font: str, mono_font: str) -> None:
        super().__init__()
        self.setWindowTitle(f"REACTOR {installed_version()} — Research Workbench")
        self.resize(1340, 840)
        self.setMinimumSize(1024, 680)
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self._keepalive: set[WorkerSignals] = set()
        self._nav_expanded = True
        self._nav_buttons: list[QPushButton] = []
        self._nav_anim: QParallelAnimationGroup | None = None
        self._marker_animation: QPropertyAnimation | None = None
        self._nav_icons = [
            (navigation_icon(name, theme.TEXT_MUTED), navigation_icon(name, theme.ACCENT_CYAN))
            for _, name in NAV_ITEMS
        ]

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
        rail_lay.setContentsMargins(12, 18, 12, 12)
        rail_lay.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 2, 2, 20)
        brand_row.setSpacing(9)
        self._brand_icon = QLabel()
        self._brand_icon.setFixedSize(34, 34)
        if ICON_PATH.exists():
            self._brand_icon.setPixmap(QPixmap(str(ICON_PATH)).scaled(
                34, 34, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
        else:
            self._brand_icon.setText("R")
        self._brand_label = QLabel("REACTOR")
        self._brand_label.setObjectName("BrandName")
        brand_row.addWidget(self._brand_icon)
        brand_row.addWidget(self._brand_label)
        brand_row.addStretch(1)
        rail_lay.addLayout(brand_row)

        self._nav_sections: list[QLabel] = []
        sections = {0: "RESEARCH", 3: "SIMULATION", 5: "INTELLIGENCE", 7: "RECORDS"}
        for idx, (label, _) in enumerate(NAV_ITEMS):
            if idx in sections:
                section = QLabel(sections[idx])
                section.setObjectName("NavSection")
                rail_lay.addWidget(section)
                self._nav_sections.append(section)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setProperty("active", idx == 0)
            btn.setProperty("compact", False)
            btn.setIcon(self._nav_icons[idx][idx == 0])
            btn.setIconSize(QSize(22, 22))
            btn.setFixedHeight(39)
            btn.setToolTip(label)
            btn.setAccessibleName(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self.navigate_to(i))
            rail_lay.addWidget(btn)
            self._nav_buttons.append(btn)

        rail_lay.addStretch(1)
        footer = QFrame()
        footer.setObjectName("NavFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(2, 12, 2, 2)
        footer_layout.setSpacing(8)
        self._version_label = QLabel(f"REACTOR  v{installed_version()}")
        self._version_label.setObjectName("NavVersion")
        footer_layout.addWidget(self._version_label)
        self._toggle_btn = QPushButton("Collapse sidebar")
        self._toggle_btn.setObjectName("RailToggle")
        self._toggle_btn.setIcon(navigation_icon("collapse", theme.TEXT_MUTED))
        self._toggle_btn.setIconSize(QSize(20, 20))
        self._toggle_btn.setAccessibleName("Collapse sidebar")
        self._toggle_btn.setToolTip("Collapse sidebar")
        self._toggle_btn.clicked.connect(self._toggle_rail)
        footer_layout.addWidget(self._toggle_btn)
        rail_lay.addWidget(footer)
        root.addWidget(self._rail)
        self._nav_marker = QFrame(self._rail)
        self._nav_marker.setObjectName("NavIndicator")
        self._nav_marker.setFixedSize(3, 25)
        self._nav_marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._nav_marker.hide()
        self._stack = AnimatedStack()

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        status_bar.showMessage("Ready · Rust core loaded")
        self._update_btn = QPushButton(f"v{installed_version()} · checking")
        self._update_btn.setToolTip("Check for REACTOR releases")
        self._update_btn.clicked.connect(self._check_update)
        status_bar.addPermanentWidget(self._update_btn)
        self._available_update: str | None = None
        self._update_running = False
        update_timer = QTimer(self)
        update_timer.setInterval(30 * 60 * 1000)
        update_timer.timeout.connect(self._poll_update)
        update_timer.start()
        QTimer.singleShot(0, self._check_update)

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
        QTimer.singleShot(0, lambda: self._move_nav_marker(self._stack.currentIndex(), False))

    def _check_update(self) -> None:
        if self._available_update:
            QDesktopServices.openUrl(QUrl(RELEASES_URL))
            return
        self._poll_update()

    def _poll_update(self) -> None:
        if self._update_running:
            return
        self._update_running = True

        def result(tag: str | None) -> None:
            if tag:
                changed = self._available_update != tag
                self._available_update = tag
                self._update_btn.setText(f"New update arrived · {tag}")
                self._update_btn.setObjectName("PrimaryButton")
                self._update_btn.style().unpolish(self._update_btn)
                self._update_btn.style().polish(self._update_btn)
                self._update_btn.setToolTip("Open GitHub release downloads")
                if changed:
                    self.statusBar().showMessage(f"New REACTOR update arrived: {tag}", 15000)
            else:
                self._available_update = None
                self._update_btn.setText(f"v{installed_version()} · up to date")
                self._update_btn.setObjectName("")
                self._update_btn.style().unpolish(self._update_btn)
                self._update_btn.style().polish(self._update_btn)
                self._update_btn.setToolTip("Check for REACTOR releases")

        def error(_message: str) -> None:
            if not self._available_update:
                self._update_btn.setText(f"v{installed_version()} · check unavailable")

        def done() -> None:
            self._update_running = False

        run_in_background(latest_update, result, error, done, self._keepalive)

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

        self._stack.switch_to(index)
        for i, btn in enumerate(self._nav_buttons):
            active = i == index
            if btn.property("active") == active:
                continue
            btn.setProperty("active", active)
            btn.setIcon(self._nav_icons[i][active])
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()
        self._move_nav_marker(index)

    def _move_nav_marker(self, index: int, animate: bool = True) -> None:
        if not 0 <= index < len(self._nav_buttons):
            return
        if self._marker_animation:
            self._marker_animation.stop()
            self._marker_animation.deleteLater()
            self._marker_animation = None
        button = self._nav_buttons[index]
        target = QPoint(button.x(), button.y() + (button.height() - self._nav_marker.height()) // 2)
        if not animate or not self._nav_marker.isVisible():
            self._nav_marker.move(target)
        else:
            motion = QPropertyAnimation(self._nav_marker, b"pos", self)
            motion.setDuration(210)
            motion.setStartValue(self._nav_marker.pos())
            motion.setEndValue(target)
            motion.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._marker_animation = motion
            motion.start()
        self._nav_marker.raise_()
        self._nav_marker.show()

    def _toggle_rail(self) -> None:
        if self._nav_anim:
            self._nav_anim.stop()
            self._nav_anim.deleteLater()
            self._nav_anim = None
        self._nav_expanded = not self._nav_expanded
        if self._marker_animation:
            self._marker_animation.stop()
        self._nav_marker.hide()
        target = NAV_EXPANDED_W if self._nav_expanded else NAV_COLLAPSED_W
        start = self._rail.width()

        for section in self._nav_sections:
            section.setVisible(self._nav_expanded)
        self._brand_label.setVisible(self._nav_expanded)
        self._version_label.setVisible(self._nav_expanded)
        for (label, _), btn in zip(NAV_ITEMS, self._nav_buttons):
            btn.setText(label if self._nav_expanded else "")
            btn.setProperty("compact", not self._nav_expanded)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        caption = "Collapse sidebar" if self._nav_expanded else "Expand sidebar"
        self._toggle_btn.setText(caption if self._nav_expanded else "")
        self._toggle_btn.setIcon(navigation_icon("collapse" if self._nav_expanded else "expand", theme.TEXT_MUTED))
        self._toggle_btn.setToolTip(caption)
        self._toggle_btn.setAccessibleName(caption)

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
        group.finished.connect(lambda: self._move_nav_marker(self._stack.currentIndex(), False))
        self._nav_anim = group
        group.start()
