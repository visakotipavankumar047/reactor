"""Beaker & Fuel Lab: visual glass-beaker liquid mixing + Rust fuel blend analysis."""

from __future__ import annotations

import json
import math
from collections import deque
from collections.abc import Callable
from typing import Any

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import reactor
from reactor.calorimetry import (
    AMBIENT_K, BOILING_K, INITIAL_WATER_KG, MAX_SOURCE_W, MODEL_REFERENCE,
    POWER_W_PER_LHV, SIMULATION_SPEED, TRANSFER_FRACTION,
    VAPORIZATION_J_KG, VirtualCalorimeter,
)
from reactor.storage import history
from reactor.ui import theme
from reactor.ui.combustion_view import paint_flame
from reactor.ui.fuel_measurements import FuelMeasurements
from reactor.ui.pages_core import make_badge, make_card, make_header, set_badge
from reactor.workers import WorkerSignals, run_in_background

LIQUID_PALETTE = [
    QColor("#CDA45A"),  # amber
    QColor("#8EC8C2"),  # teal
    QColor("#B1C6A1"),  # green
    QColor("#E9C98E"),  # gold
    QColor("#BD8F86"),  # rose
]

EXPERIMENTS: dict[str, list[tuple[str, float, float]]] = {
    "Ethanol / iso-octane · 85/15 mass %": [
        ("C2H6O", 0.85, 298.15),
        ("C8H18", 0.15, 305.15),
    ],
    "Ethanol / iso-octane · 10/90 mass %": [
        ("C2H6O", 0.10, 298.15),
        ("C8H18", 0.90, 298.15),
    ],
    "Methanol / water · reference calculation": [
        ("CH4O", 0.70, 298.15),
        ("H2O", 0.30, 320.15),
    ],
    "Heptane / iso-octane · reference calculation": [
        ("C7H16", 0.50, 298.15),
        ("C8H18", 0.50, 298.15),
    ],
    "Ethanol / acetone · reference calculation": [
        ("C2H6O", 0.60, 298.15),
        ("C3H6O", 0.40, 310.15),
    ],
}


def _blend_liquid_color(masses: list[float]) -> QColor:
    total = sum(masses)
    if total <= 0.0:
        return QColor("#334155")
    r = g = b = 0.0
    for i, m in enumerate(masses):
        c = LIQUID_PALETTE[i % len(LIQUID_PALETTE)]
        w = m / total
        r += c.red() * w
        g += c.green() * w
        b += c.blue() * w
    return QColor(int(r), int(g), int(b))


class BeakerCanvas(QWidget):
    """Graduated borosilicate lab beaker with pouring liquid, meniscus, and magnetic stir bar."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(280, 310)
        self._phase = 0.0
        self._pour_progress = 1.0  # 0.0 -> 1.0 during pouring animation
        self._result: dict[str, Any] | None = None
        self.calorimeter: VirtualCalorimeter | None = None

    def set_result(self, result: dict[str, Any], animate_pour: bool = True) -> None:
        self._result = result
        self.calorimeter = None
        self._pour_progress = 0.0 if animate_pour else 1.0
        self.update()

    def has_combustion_energy(self) -> bool:
        result = self._result or {}
        energy = result.get("total_energy_mj")
        lhv = result.get("blend_lhv_mj_kg")
        return (
            energy is not None and math.isfinite(energy * 1e6) and energy > 0
            and lhv is not None and math.isfinite(lhv) and lhv > 0
        )

    def show_fire(self, enabled: bool) -> bool:
        if enabled and self.has_combustion_energy():
            if self.calorimeter is None:
                result = self._result
                self.calorimeter = VirtualCalorimeter.from_blend(
                    result["total_energy_mj"], result["blend_lhv_mj_kg"],
                )
            self.calorimeter.heating = not (self.calorimeter.dry or self.calorimeter.exhausted)
        elif self.calorimeter:
            self.calorimeter.heating = False
        self.update()
        return bool(self.calorimeter and self.calorimeter.heating)

    def step(self, simulated_seconds: float) -> None:
        self._phase = (self._phase + 0.11) % (2.0 * math.pi * 100.0)
        if self.calorimeter is not None:
            self.calorimeter.advance(simulated_seconds)
        elif self._pour_progress < 1.0:
            self._pour_progress = min(1.0, self._pour_progress + 0.028)
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        result = self._result or {}
        thermal = self.calorimeter
        comps = result.get("components", [])
        total_mass = float(result.get("total_mass_kg", 0.0))
        blend = _blend_liquid_color([float(c["mass_kg"]) for c in comps])
        pouring = thermal is None and self._pour_progress < 0.98 and total_mass > 0.0
        if thermal is not None:
            # Tint remains representative of water; the warm backlight increases during heating.
            blend = QColor("#76b9c7").lighter(105 + int(16 * (thermal.temperature_k - AMBIENT_K)
                                                        / (BOILING_K - AMBIENT_K)))

        # A restrained optical bench with depth cues and a physical-looking glass silhouette.
        backdrop = QRadialGradient(QPointF(w * 0.5, h * 0.46), max(w, h) * 0.65)
        backdrop.setColorAt(0.0, QColor("#243943"))
        backdrop.setColorAt(1.0, QColor("#101a21"))
        p.fillRect(self.rect(), backdrop)
        bw = min(252.0, w * 0.58)
        bh = min(270.0, max(100.0, h - 142.0))
        bx = (w - bw) * 0.5
        by = max(65.0, (h - bh) * 0.5 - 2.0)
        flame_h = 0.0
        if thermal is not None:
            flame_h = min(64.0, h * 0.20)
            bh = min(215.0, max(85.0, h - 185.0))
            by = max(32.0, (h - bh - flame_h - 100.0) * 0.5)
        bottom = by + bh
        rim_h = bw * 0.19
        floor_h = rim_h * 0.77
        left_bottom, right_bottom = bx + 12.0, bx + bw - 12.0

        if thermal is not None:
            flame_base = bottom + floor_h * 0.67 + flame_h
            paint_flame(
                p, w * 0.5, flame_base, flame_h, bw * 0.42, self._phase,
                thermal.current_power_w / MAX_SOURCE_W,
            )

        shadow = QRadialGradient(QPointF(w * 0.5, bottom + 9), bw * 0.66)
        shadow.setColorAt(0.0, QColor(0, 0, 0, 180))
        shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shadow)
        if thermal is None:
            p.drawEllipse(QRectF(bx - 28, bottom - 10, bw + 56, 42))

        # Rim and rear wall of the tapered vessel.
        glass = QPainterPath()
        glass.moveTo(bx, by)
        glass.cubicTo(bx + 3, by + bh * 0.34, left_bottom - 5, bottom - 10, left_bottom, bottom)
        glass.cubicTo(bx + bw * 0.28, bottom + floor_h, bx + bw * 0.72, bottom + floor_h, right_bottom, bottom)
        glass.cubicTo(right_bottom + 5, bottom - 10, bx + bw - 3, by + bh * 0.34, bx + bw, by)
        glass.closeSubpath()

        wall = QLinearGradient(QPointF(bx, 0), QPointF(bx + bw, 0))
        wall.setColorAt(0.0, QColor(153, 209, 219, 70))
        wall.setColorAt(0.12, QColor(190, 236, 242, 26))
        wall.setColorAt(0.46, QColor(142, 189, 200, 8))
        wall.setColorAt(0.83, QColor(163, 220, 235, 32))
        wall.setColorAt(1.0, QColor(152, 205, 219, 76))
        p.setPen(QPen(QColor(165, 217, 226, 160), 1.4))
        p.setBrush(wall)
        p.drawPath(glass)
        p.setBrush(QColor(14, 24, 30, 100))
        p.setPen(QPen(QColor(176, 220, 230, 115), 1.2))
        p.drawEllipse(QRectF(bx, by - rim_h / 2, bw, rim_h))

        # Fill and meniscus are animated, with body shading and surface reflections.
        target_fill = 0.72 if total_mass > 0.0 else 0.0
        fill = (0.65 * thermal.liquid_kg / INITIAL_WATER_KG
                if thermal is not None else target_fill * self._pour_progress)
        liquid_y = bottom - bh * fill
        liquid_w = bw - 24.0 * (1.0 - fill)
        liquid_x = (w - liquid_w) * 0.5
        liquid_ellipse = QRectF(liquid_x, liquid_y - rim_h * 0.35, liquid_w, rim_h * 0.7)
        p.save()
        p.setClipPath(glass)
        if fill > 0.01:
            body = QLinearGradient(QPointF(bx, 0), QPointF(bx + bw, 0))
            body.setColorAt(0.0, blend.darker(190))
            body.setColorAt(0.18, blend.lighter(108))
            body.setColorAt(0.54, blend.darker(125))
            body.setColorAt(0.87, blend.lighter(112))
            body.setColorAt(1.0, blend.darker(175))
            p.fillRect(QRectF(bx, liquid_y, bw, bottom - liquid_y + floor_h), body)
            surface = QLinearGradient(liquid_ellipse.topLeft(), liquid_ellipse.bottomRight())
            surface.setColorAt(0.0, blend.darker(135))
            surface.setColorAt(0.5, blend.lighter(135))
            surface.setColorAt(1.0, blend.darker(115))
            p.setPen(QPen(blend.lighter(155), 1.2))
            p.setBrush(surface)
            p.drawEllipse(liquid_ellipse)

            wave = QPainterPath()
            wave.moveTo(liquid_x + 8, liquid_y)
            for i in range(1, 25):
                phase = i / 24
                amplitude = 5.0 if thermal is not None and thermal.boiling else (3.8 if pouring else 1.6)
                wave.lineTo(liquid_x + 8 + (liquid_w - 16) * phase,
                            liquid_y + math.sin(self._phase * 1.5 + i * 0.48) * amplitude)
            p.setPen(QPen(QColor(239, 255, 255, 100), 1.3))
            p.drawPath(wave)
            boiling = thermal is not None and thermal.boiling
            count = 21 if boiling else (7 if thermal is None else 0)
            for i in range(count):
                t = (self._phase * (0.4 if boiling else 0.14) + i * 0.135) % 1.0
                x = bx + bw * (0.15 + 0.7 * ((i * 0.618) % 1.0)) + math.sin(self._phase + i) * 5
                y = bottom - 9 - (bottom - liquid_y - 10) * t
                if y > liquid_y + 5:
                    radius = 2.0 + (i % 3) * 0.7 + (2.0 * t if boiling else 0.0)
                    p.setPen(QPen(QColor(240, 255, 255, 140), 0.8))
                    p.setBrush(QColor(235, 250, 255, 35))
                    p.drawEllipse(QPointF(x, y), radius, radius)
            spin = max(0.3, abs(math.cos(self._phase * 2.2)))
            p.setPen(QPen(QColor(220, 238, 240, 180), 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(w / 2 - 13 * spin, bottom - 5), QPointF(w / 2 + 13 * spin, bottom - 5))
        p.restore()

        # Feed streams merge into the surface, with moving specular drops.
        shown = comps[:5]
        for i, comp in enumerate(shown):
            if float(comp["mass_kg"]) <= 0:
                continue
            color = LIQUID_PALETTE[i % len(LIQUID_PALETTE)]
            x = bx + bw * (i + 1) / (len(shown) + 1)
            if pouring:
                nozzle_y = by - rim_h / 2 - 16
                p.setPen(QPen(QColor(180, 205, 212, 180), 1.2))
                p.setBrush(QColor("#41535b"))
                p.drawRoundedRect(QRectF(x - 5, nozzle_y - 12, 10, 17), 3, 3)
                stream = QPainterPath()
                stream.moveTo(x, nozzle_y + 5)
                stream.cubicTo(x - 1, by + 5, x + math.sin(self._phase + i) * 3,
                               liquid_y - 8, x, liquid_y)
                p.setPen(QPen(color, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(stream)
                for drop in range(3):
                    pt = stream.pointAtPercent((self._phase * 0.42 + drop * 0.33) % 1.0)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(color.lighter(150))
                    p.drawEllipse(pt, 1.8, 2.8)

        # Front glass edge, reflections, and a relative or volume-derived scale.
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(218, 250, 255, 125), 1.6))
        p.drawEllipse(QRectF(bx - 2, by - rim_h / 2, bw + 4, rim_h))
        p.setPen(QPen(QColor(213, 244, 250, 90), 2.0))
        p.drawLine(QPointF(bx + 8, by + 16), QPointF(left_bottom + 2, bottom - 12))
        p.setPen(QPen(QColor(173, 218, 228, 85), 1.0))
        p.drawLine(QPointF(bx + bw - 8, by + 16), QPointF(right_bottom - 2, bottom - 12))

        vol_l = result.get("ideal_volume_liters") if thermal is None else None
        capacity = vol_l * 1000.0 / target_fill if vol_l is not None and target_fill else None
        p.setFont(QFont(theme.MONO_FONT_FAMILY, 8))
        for i in range(1, 5):
            fraction = i * 0.2
            y = bottom - bh * fraction
            x = bx + bw - 12.0
            p.setPen(QPen(QColor(194, 229, 234, 155), 1.0))
            p.drawLine(QPointF(x - 12, y), QPointF(x, y))
            # No invented millilitre readings for unknown density or an empty glass.
            tick = f"{capacity * fraction:.0f} mL" if capacity is not None else f"{fraction:.0%}"
            p.setPen(QColor("#d4e8eb"))
            p.drawText(QRectF(x - 67, y - 8, 50, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, tick)

        if thermal is not None:
            if thermal.boiling:
                # Represent visible condensation plumes above the water surface.
                p.setPen(Qt.PenStyle.NoPen)
                for i in range(8):
                    travel = (self._phase * 0.11 + i * 0.127) % 1.0
                    x = w * 0.5 + math.sin(self._phase * 0.65 + i * 1.8) * bw * (0.12 + travel * 0.2)
                    y = by - 7.0 - travel * min(52.0, by)
                    radius = 6.0 + 15.0 * travel
                    mist = QRadialGradient(QPointF(x, y), radius)
                    mist.setColorAt(0.0, QColor(222, 241, 246, int(67 * (1.0 - travel))))
                    mist.setColorAt(1.0, QColor(222, 241, 246, 0))
                    p.setBrush(mist)
                    p.drawEllipse(QPointF(x, y), radius, radius)

            probe_x = bx + bw * 0.31
            probe_top = max(6.0, by - 20.0)
            probe_bottom = max(probe_top + 12.0, bottom - 8.0)
            p.setPen(QPen(QColor("#b6c8ca"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(probe_x, probe_top), QPointF(probe_x, probe_bottom))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#e6f1f1"))
            p.drawEllipse(QPointF(probe_x, probe_bottom), 3.0, 3.0)
            p.setPen(QColor(theme.TEXT_PRIMARY))
            p.setFont(QFont(theme.MONO_FONT_FAMILY, 11, QFont.Weight.DemiBold))
            p.drawText(QRectF(8, h - 36, w - 16, 18), Qt.AlignmentFlag.AlignCenter,
                       f"{thermal.temperature_k - 273.15:.2f} °C · {thermal.liquid_kg * 1000:.1f} g")
            p.setPen(QColor(theme.TEXT_MUTED))
            p.setFont(QFont(theme.UI_FONT_FAMILY, 9))
            p.drawText(QRectF(8, h - 18, w - 16, 15), Qt.AlignmentFlag.AlignCenter,
                       "Boiling · water receiver" if thermal.boiling else
                       ("Dry receiver · heating stopped" if thermal.dry else "Water calorimeter · simulated"))
            return

        p.setPen(QColor(theme.TEXT_PRIMARY))
        p.setFont(QFont(theme.UI_FONT_FAMILY, 10, QFont.Weight.DemiBold))
        caption = "Choose a sample and calculate" if not comps else (
            f"{total_mass:.3f} kg  ·  " + (f"{vol_l:.3f} L ideal" if vol_l is not None else "Volume unavailable")
        )
        p.drawText(QRectF(8, h - 36, w - 16, 18), Qt.AlignmentFlag.AlignCenter, caption)
        p.setFont(QFont(theme.MONO_FONT_FAMILY, 8))
        p.setPen(QColor(theme.TEXT_MUTED))
        p.drawText(QRectF(8, h - 18, w - 16, 15), Qt.AlignmentFlag.AlignCenter,
                   "Conceptual animation · color is illustrative")


class BeakerLabPage(QWidget):
    """Screen 8: Interactive Beaker Mixing & Fuel Blend Experiment Lab."""

    def __init__(
        self,
        keepalive: set[WorkerSignals],
        on_recorded: Callable[[], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__()
        self._keepalive = keepalive
        self._on_recorded = on_recorded
        self._on_status = on_status
        self._playing = True
        self._input_revision = 0
        self._current_result = False
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "Fuel testing laboratory",
                "Sample composition, calculated fuel properties and reported instrument measurements.",
                "Research use",
                "BadgeCyan",
            )
        )

        # Preset & action bar
        top_card, top_lay = make_card()
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Sample model"))
        self._preset = QComboBox()
        self._preset.addItems(list(EXPERIMENTS.keys()))
        self._preset.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._preset.setMinimumContentsLength(18)
        self._preset.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._preset.setToolTip(self._preset.currentText())
        self._preset.currentTextChanged.connect(self._preset.setToolTip)
        self._preset.currentTextChanged.connect(self._load_preset)
        add_btn = QPushButton("+ Component")
        add_btn.clicked.connect(self._add_row)
        rm_btn = QPushButton("Remove")
        rm_btn.clicked.connect(self._remove_row)
        self._run_btn = QPushButton("Pour && calculate")
        self._run_btn.setObjectName("PrimaryButton")
        self._run_btn.clicked.connect(self.run_experiment)
        bar.addWidget(self._preset, stretch=1)
        bar.addWidget(add_btn)
        bar.addWidget(rm_btn)
        bar.addWidget(self._run_btn)
        top_lay.addLayout(bar)

        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Chemical formula", "Mass (kg)", "Temperature (K)"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.verticalHeader().setVisible(False)
        self._table.setMaximumHeight(122)
        top_lay.addWidget(self._table)
        root.addWidget(top_card)

        # Main workspace: Beaker + Detailed Results/Applications
        splitter = QSplitter(Qt.Orientation.Horizontal)

        beaker_card, beaker_lay = make_card()
        b_hdr = QHBoxLayout()
        b_title = QLabel("Sample visualization")
        b_title.setObjectName("SectionTitle")
        self._status_badge = make_badge("Ready", "BadgeCyan")
        self._play_btn = QPushButton("Pause")
        self._play_btn.clicked.connect(self._toggle_play)
        replay_btn = QPushButton("Replay")
        replay_btn.setToolTip("Return to the sample and replay pouring")
        replay_btn.clicked.connect(self._replay_pour)
        b_hdr.addWidget(b_title)
        b_hdr.addWidget(self._status_badge)
        b_hdr.addStretch(1)
        b_hdr.addWidget(replay_btn)
        b_hdr.addWidget(self._play_btn)
        beaker_lay.addLayout(b_hdr)

        self._beaker = BeakerCanvas()
        beaker_lay.addWidget(self._beaker, stretch=1)
        fire_row = QHBoxLayout()
        self._fire_btn = QPushButton("Start heating")
        self._fire_btn.setObjectName("PrimaryButton")
        self._fire_btn.setCheckable(True)
        self._fire_btn.setEnabled(False)
        self._fire_btn.toggled.connect(self._toggle_fire)
        self._fire_note = QLabel("Calculate a supported sample to enable virtual calorimetry.")
        self._fire_note.setObjectName("Muted")
        self._fire_note.setWordWrap(True)
        fire_row.addWidget(self._fire_btn)
        fire_row.addWidget(self._fire_note, stretch=1)
        beaker_lay.addLayout(fire_row)

        # Detailed results & "How it can be used"
        right_card, right_lay = make_card("Inspector")
        tabs = QTabWidget()

        # Tab 1: Results, Use-Case Guide & Plot
        res_tab = QWidget()
        res_lay = QVBoxLayout(res_tab)
        res_lay.setContentsMargins(10, 10, 10, 10)
        res_lay.setSpacing(10)

        calculated = QLabel("Calculated from curated reference constants · ideal model")
        calculated.setObjectName("PageSubtitle")
        calculated.setWordWrap(True)
        res_lay.addWidget(calculated)
        first_row = QHBoxLayout()
        second_row = QHBoxLayout()
        self._k_lhv = self._mini_kpi(first_row, "LHV", "MJ/kg")
        self._k_rho = self._mini_kpi(first_row, "Ideal density", "kg/m³")
        self._k_afr = self._mini_kpi(second_row, "Stoich AFR", "kg air/kg")
        self._k_ene = self._mini_kpi(second_row, "Energy", "MJ")
        res_lay.addLayout(first_row)
        res_lay.addLayout(second_row)

        self._energy_plot = pg.PlotWidget()
        self._energy_plot.setBackground(theme.BG_PANEL)
        self._energy_plot.setTitle("Calculated energy contribution (MJ)", color=theme.TEXT_PRIMARY, size="10pt")
        self._energy_plot.showGrid(x=True, y=True, alpha=0.18)
        self._energy_plot.setMaximumHeight(150)
        res_lay.addWidget(self._energy_plot)

        self._usage_box = QPlainTextEdit()
        self._usage_box.setReadOnly(True)
        self._usage_box.setPlaceholderText("Run the calculation to inspect constituent contributions and model limitations.")
        res_lay.addWidget(self._usage_box, stretch=1)

        # Tab 2: Reference Fuels & Full Rust JSON
        ref_tab = QWidget()
        ref_lay = QVBoxLayout(ref_tab)
        ref_lay.setContentsMargins(10, 10, 10, 10)
        ref_lay.setSpacing(8)
        ref_lbl = QLabel("Documented Handbook Fuels (NIST/Perry's reference constants; other formulas run mass balance only):")
        ref_lbl.setObjectName("Muted")
        ref_lbl.setWordWrap(True)
        ref_lay.addWidget(ref_lbl)
        self._ref_table = QTableWidget(0, 5)
        self._ref_table.setHorizontalHeaderLabels(["Formula", "Name", "LHV (MJ/kg)", "ρ (kg/m³)", "Stoich O₂"])
        self._ref_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._ref_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._ref_table.verticalHeader().setVisible(False)
        self._ref_table.setMaximumHeight(165)
        ref_lay.addWidget(self._ref_table)
        self._raw_json = QPlainTextEdit()
        self._raw_json.setReadOnly(True)
        ref_lay.addWidget(self._raw_json, stretch=1)

        tabs.addTab(res_tab, "Calculated")
        self._tabs = tabs
        self._thermal_tab = self._make_thermal_tab()
        tabs.addTab(self._thermal_tab, "Thermal simulation")
        tabs.addTab(FuelMeasurements(on_recorded, on_status), "Lab measurements")
        tabs.addTab(ref_tab, "Reference data")
        right_lay.addWidget(tabs)

        splitter.addWidget(beaker_card)
        splitter.addWidget(right_card)
        splitter.setSizes([420, 600])
        root.addWidget(splitter, stretch=1)

        self._populate_reference_fuels()
        self._table.itemChanged.connect(self._sample_changed)
        self._load_preset(self._preset.currentText())

    def _mini_kpi(self, row: QHBoxLayout, label: str, unit: str) -> QLabel:
        card, lay = make_card("ElevatedCard")
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(2)
        t = QLabel(f"{label} ({unit})")
        t.setObjectName("PageSubtitle")
        v = QLabel("—")
        v.setObjectName("MetricValue")
        v.setStyleSheet("font-size: 16px;")
        t.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(v)
        row.addWidget(card, stretch=1)
        return v

    def _populate_reference_fuels(self) -> None:
        fuels = reactor.list_reference_fuels()
        self._ref_table.setRowCount(len(fuels))
        for i, f in enumerate(fuels):
            self._ref_table.setItem(i, 0, QTableWidgetItem(f["formula"]))
            self._ref_table.setItem(i, 1, QTableWidgetItem(f["name"]))
            self._ref_table.setItem(i, 2, QTableWidgetItem(f"{f['lhv_mj_kg']:.1f}"))
            self._ref_table.setItem(i, 3, QTableWidgetItem(f"{f['density_kg_m3']:.1f}"))
            self._ref_table.setItem(i, 4, QTableWidgetItem(f"{f['stoich_o2_kg_per_kg']:.3f}"))

    def _load_preset(self, name: str) -> None:
        rows = EXPERIMENTS.get(name, [])
        self._sample_changed()
        self._table.setRowCount(len(rows))
        for i, (formula, mass, temp_k) in enumerate(rows):
            self._table.setItem(i, 0, QTableWidgetItem(formula))
            self._table.setItem(i, 1, QTableWidgetItem(f"{mass:.3f}"))
            self._table.setItem(i, 2, QTableWidgetItem(f"{temp_k:.2f}"))

    def _add_row(self) -> None:
        r = self._table.rowCount()
        self._table.insertRow(r)
        self._table.setItem(r, 0, QTableWidgetItem("H2O"))
        self._table.setItem(r, 1, QTableWidgetItem("0.250"))
        self._table.setItem(r, 2, QTableWidgetItem("298.15"))

    def _remove_row(self) -> None:
        r = self._table.currentRow()
        if r >= 0 and self._table.rowCount() > 1:
            self._table.removeRow(r)
            self._sample_changed()

    def _sample_changed(self, *_: Any) -> None:
        self._input_revision += 1
        self._current_result = False
        self._fire_btn.setChecked(False)
        self._beaker.calorimeter = None
        self._beaker.update()
        self._clear_thermal_readings()
        self._refresh_fire_control()

    def _refresh_fire_control(self) -> None:
        model = self._beaker.calorimeter
        finished = model is not None and (model.dry or model.exhausted)
        available = self._current_result and self._beaker.has_combustion_energy() and not finished
        self._fire_btn.setEnabled(available)
        if finished:
            self._fire_note.setText("Virtual run complete. Replay the sample to reset the receiver.")
        elif available:
            self._fire_note.setText("Virtual heating and cooling · calculated readings.")
        elif self._current_result:
            self._fire_note.setText("No positive calculated combustion energy is available for this sample.")
        else:
            self._fire_note.setText("Calculate a supported sample to enable virtual calorimetry.")

    def _make_thermal_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        note = QLabel(
            f"Water receiver · 101.325 kPa · {SIMULATION_SPEED:g}× simulated time. "
            "Fuel reference energy supplies the virtual heat source."
        )
        note.setWordWrap(True)
        note.setObjectName("PageSubtitle")
        layout.addWidget(note)

        self._thermal_phase = make_badge("Ready", "BadgeCyan")
        phase_row = QHBoxLayout()
        phase_row.addWidget(self._thermal_phase)
        self._thermal_time = QLabel("0.0 s")
        self._thermal_time.setObjectName("Mono")
        phase_row.addStretch(1)
        phase_row.addWidget(self._thermal_time)
        layout.addLayout(phase_row)
        self._water_level = QProgressBar()
        self._water_level.setRange(0, 1000)
        self._water_level.setValue(1000)
        self._water_level.setTextVisible(False)
        self._water_level.setAccessibleName("Remaining water")
        self._water_level.setMaximumHeight(6)
        layout.addWidget(self._water_level)

        first = QHBoxLayout()
        second = QHBoxLayout()
        third = QHBoxLayout()
        self._thermal_temp = self._mini_kpi(first, "Receiver", "°C")
        self._thermal_liquid = self._mini_kpi(first, "Water left", "g")
        self._thermal_vapor = self._mini_kpi(first, "Vaporized", "g")
        self._thermal_power = self._mini_kpi(second, "Source", "W")
        self._thermal_rate = self._mini_kpi(second, "Vapor rate", "g/min")
        self._thermal_received = self._mini_kpi(second, "Heat in", "kJ")
        self._thermal_stored = self._mini_kpi(third, "Retained", "kJ")
        self._thermal_vapor_energy = self._mini_kpi(third, "Steam energy", "kJ")
        self._thermal_lost = self._mini_kpi(third, "Heat loss", "kJ")
        for row in (first, second, third):
            layout.addLayout(row)

        self._thermal_plot = pg.PlotWidget()
        self._thermal_plot.setBackground(theme.BG_PANEL)
        self._thermal_plot.setLabel("left", "Receiver temperature", units="°C")
        self._thermal_plot.setLabel("bottom", "Simulated time", units="s")
        self._thermal_plot.showGrid(x=True, y=True, alpha=0.18)
        self._thermal_curve = self._thermal_plot.plot(pen=pg.mkPen(theme.ACCENT_CYAN, width=2))
        self._thermal_plot.addItem(pg.InfiniteLine(
            pos=BOILING_K - 273.15, angle=0,
            pen=pg.mkPen(theme.STATUS_WARNING, width=1, style=Qt.PenStyle.DashLine),
            label="Boiling point", labelOpts={"position": 0.82, "color": theme.STATUS_WARNING},
        ), ignoreBounds=True)
        self._thermal_points: deque[tuple[float, float]] = deque(maxlen=600)
        layout.addWidget(self._thermal_plot, stretch=1)

        self._thermal_detail = QLabel("Start virtual heating to view the energy balance.")
        self._thermal_detail.setWordWrap(True)
        self._thermal_detail.setObjectName("Muted")
        layout.addWidget(self._thermal_detail)

        assumptions = QLabel(
            f"Assumed setup · {INITIAL_WATER_KG * 1000:g} g water · {TRANSFER_FRACTION:.0%} transfer. "
            f"Latent heat {VAPORIZATION_J_KG / 1000:g} kJ/kg. "
            f"Source power model: {POWER_W_PER_LHV:g} W per MJ/kg, capped at {MAX_SOURCE_W:g} W. "
            f'<a href="{MODEL_REFERENCE}">Phase-change reference</a>. '
            "Below-boiling evaporation and actual fuel vaporization are outside this model."
        )
        assumptions.setWordWrap(True)
        assumptions.setOpenExternalLinks(True)
        assumptions.setObjectName("Muted")
        layout.addWidget(assumptions)
        return tab

    def _clear_thermal_readings(self) -> None:
        self._thermal_points.clear()
        self._thermal_curve.setData([], [])
        for label in (self._thermal_temp, self._thermal_liquid, self._thermal_vapor,
                      self._thermal_power, self._thermal_rate, self._thermal_received,
                      self._thermal_stored, self._thermal_vapor_energy, self._thermal_lost):
            label.setText("—")
        self._thermal_time.setText("0.0 s")
        self._water_level.setValue(1000)
        set_badge(self._thermal_phase, "Ready", "BadgeCyan")
        self._thermal_detail.setText("Start virtual heating to view the energy balance.")

    def _update_thermal_readings(self) -> None:
        model = self._beaker.calorimeter
        if model is None:
            return
        temperature = model.temperature_k - 273.15
        self._thermal_temp.setText(f"{temperature:.2f}")
        self._thermal_time.setText(f"{model.elapsed_s:.1f} s")
        self._water_level.setValue(round(1000 * model.liquid_kg / INITIAL_WATER_KG))
        self._thermal_liquid.setText(f"{model.liquid_kg * 1000:.2f}")
        self._thermal_vapor.setText(f"{model.vaporized_kg * 1000:.2f}")
        self._thermal_rate.setText(f"{model.evaporation_kg_s * 60000:.3f}")
        self._thermal_power.setText(f"{model.current_power_w:.1f}")
        self._thermal_received.setText(f"{model.heat_received_j / 1000:.3f}")
        self._thermal_stored.setText(f"{model.stored_j / 1000:.3f}")
        self._thermal_vapor_energy.setText(f"{model.vapor_energy_j / 1000:.3f}")
        self._thermal_lost.setText(f"{model.heat_lost_j / 1000:.3f}")
        if model.dry:
            state, style = "Dry · stopped", "BadgeWarning"
        elif model.boiling:
            state, style = "Boiling · phase change", "BadgeWarning"
        elif model.heating:
            state, style = "Heating", "BadgeSuccess"
        elif model.exhausted:
            state, style = "Energy depleted", "BadgeWarning"
        else:
            state, style = "Cooling", "BadgeCyan"
        if self._thermal_phase.text() != state:
            set_badge(self._thermal_phase, state, style)
        self._thermal_detail.setText(
            f"Source energy: {model.released_j / 1000:.3f} kJ · "
            f"Remaining reserve: {(model.available_j - model.released_j) / 1e6:.4f} MJ"
        )
        if not self._thermal_points or model.elapsed_s - self._thermal_points[-1][0] >= 5.0:
            self._thermal_points.append((model.elapsed_s, temperature))
            times, temperatures = zip(*self._thermal_points)
            self._thermal_curve.setData(list(times), list(temperatures))

    def _toggle_fire(self, enabled: bool) -> None:
        before = self._beaker.calorimeter
        active = self._beaker.show_fire(enabled and self._current_result)
        self._fire_btn.setText("Stop heating" if active else "Start heating")
        if active:
            if before is not self._beaker.calorimeter:
                self._clear_thermal_readings()
            self._tabs.setCurrentWidget(self._thermal_tab)
            self._update_thermal_readings()
            if self.isVisible():
                self._playing = True
                self._play_btn.setText("Pause")
                self._timer.start()
        elif self._beaker.calorimeter is not None:
            self._update_thermal_readings()

    def _tick(self) -> None:
        self._beaker.step(self._timer.interval() / 1000 * SIMULATION_SPEED)
        model = self._beaker.calorimeter
        if model is not None:
            if not model.heating and self._fire_btn.isChecked():
                self._fire_btn.setChecked(False)
                self._refresh_fire_control()
            self._update_thermal_readings()

    def _toggle_play(self) -> None:
        self._playing = not self._playing
        self._play_btn.setText("Pause" if self._playing else "Play")
        if self._playing and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()

    def _replay_pour(self) -> None:
        if self._beaker._result is not None:
            self._fire_btn.setChecked(False)
            self._beaker.set_result(self._beaker._result, animate_pour=True)
            self._clear_thermal_readings()
            self._refresh_fire_control()
            self._tabs.setCurrentIndex(0)
            if self._playing:
                self._timer.start()

    def run_experiment(self) -> None:
        self._sample_changed()
        revision = self._input_revision
        try:
            comps = []
            for r in range(self._table.rowCount()):
                f_txt = (self._table.item(r, 0).text() if self._table.item(r, 0) else "").strip()
                m_txt = (self._table.item(r, 1).text() if self._table.item(r, 1) else "").strip()
                t_txt = (self._table.item(r, 2).text() if self._table.item(r, 2) else "").strip()
                comps.append(
                    {
                        "formula": f_txt,
                        "mass_kg": float(m_txt),
                        "temperature_k": float(t_txt),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            set_badge(self._status_badge, "INVALID INPUT", "BadgeDanger")
            self._usage_box.setPlainText(f"Input parse error: {exc}")
            return

        self._run_btn.setEnabled(False)
        set_badge(self._status_badge, "Calculating", "BadgeCyan")
        self._on_status("Calculating fuel reference properties…")

        def ok(res: dict[str, Any]) -> None:
            supported = res["status"] == "supported"
            set_badge(
                self._status_badge,
                "Calculated" if supported else "Mass only",
                "BadgeSuccess" if supported else "BadgeWarning",
            )
            self._beaker.set_result(res, animate_pour=True)
            self._current_result = revision == self._input_revision
            self._refresh_fire_control()
            if self._playing:
                self._timer.start()

            lhv = res.get("blend_lhv_mj_kg")
            afr = res.get("stoich_air_fuel_ratio")
            rho = res.get("ideal_density_kg_m3")
            ene = res.get("total_energy_mj")
            self._k_lhv.setText(f"{lhv:.2f}" if lhv is not None else "N/A")
            self._k_afr.setText(f"{afr:.2f}" if afr is not None else "N/A")
            self._k_rho.setText(f"{rho:.1f}" if rho is not None else "N/A")
            self._k_ene.setText(f"{ene:.2f}" if ene is not None else "N/A")

            self._energy_plot.clear()
            c_list = res["components"]
            if supported and c_list:
                xs = np.arange(len(c_list))
                heights = [c["lhv_contribution_mj"] or 0.0 for c in c_list]
                bar = pg.BarGraphItem(x=xs, height=heights, width=0.52, brush=theme.ACCENT_CYAN)
                self._energy_plot.addItem(bar)
                self._energy_plot.getAxis("bottom").setTicks([[(i, c["formula"]) for i, c in enumerate(c_list)]])

            self._usage_box.setPlainText(self._build_usage_guide(res))
            self._raw_json.setPlainText(json.dumps(res, indent=2))

            summary = " + ".join(f"{c['mass_kg']:.2f}kg {c['formula']}" for c in c_list)
            history.record_run(
                "fuel_experiment",
                f"Beaker: {summary}",
                "Rust reactor.analyze_fuel_blend",
                res["status"],
                {"components": comps},
                res,
            )
            self._on_recorded()

        def err(msg: str) -> None:
            set_badge(self._status_badge, "ERROR", "BadgeDanger")
            self._usage_box.setPlainText(msg)

        def done() -> None:
            self._run_btn.setEnabled(True)
            self._on_status("Ready")

        run_in_background(
            lambda: reactor.analyze_fuel_blend(comps),
            ok,
            err,
            done,
            self._keepalive,
        )

    def _build_usage_guide(self, res: dict[str, Any]) -> str:
        lines = ["=== EXPERIMENT SUMMARY ==="]
        for c in res["components"]:
            ref_tag = c["name"] if c["reference_known"] else "No fuel reference data"
            lines.append(
                f"• {c['formula']} ({ref_tag}): {c['mass_kg']:.3f} kg ({c['mass_fraction']*100:.1f}% mass)"
            )

        lines.append("")
        if res["status"] == "supported" and res["blend_lhv_mj_kg"] is not None:
            lhv = res["blend_lhv_mj_kg"]
            afr = res["stoich_air_fuel_ratio"]
            e_mj = res["total_energy_mj"]
            e_kwh = e_mj / 3.6
            vol_l = res["ideal_volume_liters"]
            lines += [
                "=== IDEAL MODEL INTERPRETATION ===",
                f"1. Energy Budgeting: {res['total_mass_kg']:.3f} kg (~{vol_l:.3f} L ideal) carries {e_mj:.2f} MJ ({e_kwh:.2f} kWh thermal) at {lhv:.2f} MJ/kg LHV.",
                f"2. Air/Oxidizer Sizing: Complete theoretical oxidation requires {afr:.2f} kg dry air per kg of blend ({res['stoich_o2_kg_per_kg']:.3f} kg O2/kg) before excess-air margin.",
                "3. Blend Trade-off Screening: Compare oxygenate/water dilution directly (water lowers LHV proportionally without changing theoretical O2 per kg of pure fuel).",
            ]
        else:
            missing = ", ".join(res.get("unsupported_formulas", []))
            lines += [
                "=== AVAILABLE CALCULATIONS ===",
                f"• Mass balance & fractions succeeded, but curated fuel constants are missing for: {missing}.",
                "• REACTOR withholds heating value, density, and air-fuel ratio instead of fabricating estimates.",
                "• You can still inspect those formulas in Chemical Explorer, 3D Viewer, or ESOL Predictions.",
            ]

        lines.append("")
        lines.append("=== IMPORTANT LIMITATIONS & SAFETY ===")
        for w in res["warnings"]:
            lines.append(f"⚠ {w}")
        return "\n".join(lines)

    def showEvent(self, event: Any) -> None:  # noqa: N802
        if self._playing and self._beaker._result is not None:
            self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event: Any) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)
