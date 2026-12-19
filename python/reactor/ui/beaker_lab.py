"""Beaker & Fuel Lab: visual glass-beaker liquid mixing + Rust fuel blend analysis."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import reactor
from reactor.storage import history
from reactor.ui import theme
from reactor.ui.pages_core import make_badge, make_card, make_header, set_badge
from reactor.workers import WorkerSignals, run_in_background

LIQUID_PALETTE = [
    QColor("#38BDF8"),  # cyan
    QColor("#A78BFA"),  # violet
    QColor("#34D399"),  # emerald
    QColor("#FBBF24"),  # amber
    QColor("#FB7185"),  # coral
]

EXPERIMENTS: dict[str, list[tuple[str, float, float]]] = {
    "E85-Style Fuel Blend (85% Ethanol + 15% Iso-octane)": [
        ("C2H6O", 0.85, 298.15),
        ("C8H18", 0.15, 305.15),
    ],
    "Gasohol E10 Blend (10% Ethanol + 90% Iso-octane)": [
        ("C2H6O", 0.10, 298.15),
        ("C8H18", 0.90, 298.15),
    ],
    "Hydrous Methanol Dilution (70% CH4O + 30% H2O)": [
        ("CH4O", 0.70, 298.15),
        ("H2O", 0.30, 320.15),
    ],
    "Primary Reference Fuel (n-Heptane + Iso-octane)": [
        ("C7H16", 0.50, 298.15),
        ("C8H18", 0.50, 298.15),
    ],
    "Custom Formula Mix (Ethanol + Acetone)": [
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
        self.setMinimumSize(300, 330)
        self._phase = 0.0
        self._pour_progress = 1.0  # 0.0 -> 1.0 during pouring animation
        self._result: dict[str, Any] | None = None

    def set_result(self, result: dict[str, Any], animate_pour: bool = True) -> None:
        self._result = result
        self._pour_progress = 0.0 if animate_pour else 1.0
        self.update()

    def step(self) -> None:
        self._phase = (self._phase + 0.11) % (2.0 * math.pi * 100.0)
        if self._pour_progress < 1.0:
            self._pour_progress = min(1.0, self._pour_progress + 0.028)
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        p.fillRect(self.rect(), QColor(theme.BG_ELEVATED))

        if not self._result:
            p.setPen(QColor(theme.TEXT_MUTED))
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Choose a fuel preset or enter formulas,\nthen click 'Pour & Run Experiment'.",
            )
            return

        comps = self._result["components"]
        masses = [float(c["mass_kg"]) for c in comps]
        total_mass = float(self._result["total_mass_kg"])
        blend = _blend_liquid_color(masses)

        # Beaker geometry
        bw = min(210.0, w * 0.56)
        bh = min(230.0, h * 0.64)
        bx = w * 0.50 - bw * 0.50
        by = h * 0.54 - bh * 0.50 + 18.0
        beaker = QRectF(bx, by, bw, bh)

        # Animated pouring streams from top pipettes while pouring
        n = max(1, len(comps))
        pouring = self._pour_progress < 0.98 and total_mass > 0.0
        for i, c in enumerate(comps):
            col = LIQUID_PALETTE[i % len(LIQUID_PALETTE)]
            px = bx + bw * (i + 1) / (n + 1)
            # Pipette nozzle at top with formula label cleanly above it
            p.setPen(col)
            p.setFont(QFont(theme.MONO_FONT_FAMILY, 8, QFont.Weight.DemiBold))
            p.drawText(
                QRectF(px - 34, 2, 68, 14),
                Qt.AlignmentFlag.AlignCenter,
                c["formula"],
            )
            p.setPen(QPen(QColor("#64748B"), 2.0))
            p.setBrush(QColor("#1E293B"))
            p.drawRoundedRect(QRectF(px - 6, 18, 12, 24), 3, 3)

            if pouring and float(c["mass_kg"]) > 0.0:
                stream_bottom = by + bh * (1.0 - 0.72 * self._pour_progress)
                p.setPen(QPen(col, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(px, 42), QPointF(px, stream_bottom))
                # Droplets along stream
                for d in range(3):
                    t = (self._phase * 0.45 + d * 0.33) % 1.0
                    dy = 44.0 + (stream_bottom - 44.0) * t
                    p.setBrush(col.lighter(120))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(px, dy), 3.0, 3.0)

        # Liquid fill height scales smoothly during pour
        target_fill = 0.72 if total_mass > 0.0 else 0.05
        fill_frac = target_fill * self._pour_progress
        liq_h = max(0.0, bh * fill_frac - 4.0)
        liq_top = by + bh - liq_h - 3.0

        clip = QPainterPath()
        clip.addRoundedRect(beaker.adjusted(3, 3, -3, -3), 12, 12)
        p.save()
        p.setClipPath(clip)

        if liq_h > 2.0:
            liq_rect = QRectF(bx + 3, liq_top, bw - 6, liq_h + 6)
            grad = QLinearGradient(liq_rect.topLeft(), liq_rect.bottomRight())
            grad.setColorAt(0.0, blend.lighter(115))
            grad.setColorAt(1.0, blend.darker(145))
            p.fillRect(liq_rect, grad)

            # Animated wave + meniscus
            wave = QPainterPath()
            wave.moveTo(bx, liq_top)
            amp = 4.5 if pouring else 2.2
            for s in range(0, 21):
                wx = bx + bw * (s / 20.0)
                wy = liq_top + math.sin(self._phase * 1.6 + s * 0.45) * amp
                wave.lineTo(wx, wy)
            p.setPen(QPen(QColor(255, 255, 255, 110), 2.0))
            p.drawPath(wave)

            # Rising mixing bubbles inside liquid
            for k in range(5):
                t = (self._phase * 0.18 + k * 0.21) % 1.0
                bub_x = bx + bw * (0.2 + 0.15 * k) + math.sin(self._phase + k) * 5.0
                bub_y = by + bh - 14.0 - (liq_h - 16.0) * t
                if bub_y > liq_top + 6:
                    p.setBrush(QColor(255, 255, 255, 55))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(bub_x, bub_y), 3.0, 3.0)

            # Spinning PTFE magnetic stir bar at bottom of beaker
            bar_w = 24.0 * max(0.25, abs(math.cos(self._phase * 2.2)))
            bar_rect = QRectF(beaker.center().x() - bar_w * 0.5, by + bh - 12.0, bar_w, 6.0)
            p.setBrush(QColor("#F8FAFC"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(bar_rect, 3, 3)

        p.restore()

        # Glass beaker outline + rim + graduation ticks
        p.setPen(QPen(QColor("#94A3B8"), 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(beaker, 14, 14)
        # Flared top lip
        p.drawLine(QPointF(bx - 8, by), QPointF(bx + bw + 8, by))

        vol_l = self._result.get("ideal_volume_liters")
        cap_ml = max(100.0, (vol_l * 1000.0 / 0.72) if vol_l else 1000.0)
        p.setFont(QFont(theme.MONO_FONT_FAMILY, 8))
        for step_idx in range(1, 5):
            frac = step_idx * 0.2
            ty = by + bh * (1.0 - frac)
            p.setPen(QPen(QColor("#64748B"), 1.2))
            p.drawLine(QPointF(bx + bw - 16, ty), QPointF(bx + bw - 4, ty))
            p.setPen(QColor(theme.TEXT_MUTED))
            ml_val = cap_ml * (frac / 0.72) if vol_l else step_idx * 250
            p.drawText(
                QRectF(bx + bw - 68, ty - 8, 48, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{ml_val:.0f}mL",
            )

        # Bottom summary strip
        t_k = self._result.get("ideal_mix_temp_k")
        t_str = f"{t_k:.1f} K ({t_k - 273.15:.1f} °C)" if t_k is not None else "—"
        lhv = self._result.get("blend_lhv_mj_kg")
        lhv_str = f"{lhv:.2f} MJ/kg" if lhv is not None else "LHV: N/A"
        p.setPen(QColor(theme.TEXT_PRIMARY))
        p.setFont(QFont(theme.MONO_FONT_FAMILY, 8))
        p.drawText(
            QRectF(8, by + bh + 8, w - 16, 22),
            Qt.AlignmentFlag.AlignCenter,
            f"{total_mass:.3f} kg · {t_str} · {lhv_str}",
        )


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
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "Beaker & Fuel Lab",
                "Mix any chemical formulas in a visual beaker and analyze ideal fuel energy, density, and stoichiometry in Rust.",
                "Nonreactive Lab Model",
                "BadgeCyan",
            )
        )

        # Preset & action bar
        top_card, top_lay = make_card()
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Experiment Preset:"))
        self._preset = QComboBox()
        self._preset.addItems(list(EXPERIMENTS.keys()))
        self._preset.currentTextChanged.connect(self._load_preset)
        add_btn = QPushButton("Add Component")
        add_btn.clicked.connect(self._add_row)
        rm_btn = QPushButton("Remove")
        rm_btn.clicked.connect(self._remove_row)
        self._run_btn = QPushButton("Pour && Run Experiment")
        self._run_btn.setObjectName("PrimaryButton")
        self._run_btn.clicked.connect(self.run_experiment)
        bar.addWidget(self._preset, stretch=1)
        bar.addWidget(add_btn)
        bar.addWidget(rm_btn)
        bar.addWidget(self._run_btn)
        top_lay.addLayout(bar)

        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Formula (e.g. C2H6O, C8H18, H2O, CH4)", "Mass (kg)", "Temp (K)"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.verticalHeader().setVisible(False)
        self._table.setMaximumHeight(122)
        top_lay.addWidget(self._table)
        root.addWidget(top_card)

        # Main workspace: Beaker + Detailed Results/Applications
        splitter = QSplitter(Qt.Orientation.Horizontal)

        beaker_card, beaker_lay = make_card()
        b_hdr = QHBoxLayout()
        b_title = QLabel("Visual Beaker & Liquid")
        b_title.setObjectName("SectionTitle")
        self._status_badge = make_badge("Idle", "BadgeCyan")
        self._play_btn = QPushButton("Pause")
        self._play_btn.clicked.connect(self._toggle_play)
        replay_btn = QPushButton("Replay Pour")
        replay_btn.clicked.connect(self._replay_pour)
        b_hdr.addWidget(b_title)
        b_hdr.addWidget(self._status_badge)
        b_hdr.addStretch(1)
        b_hdr.addWidget(replay_btn)
        b_hdr.addWidget(self._play_btn)
        beaker_lay.addLayout(b_hdr)

        self._beaker = BeakerCanvas()
        beaker_lay.addWidget(self._beaker, stretch=1)

        # Detailed results & "How it can be used"
        right_card, right_lay = make_card("Inspector")
        tabs = QTabWidget()

        # Tab 1: Results, Use-Case Guide & Plot
        res_tab = QWidget()
        res_lay = QVBoxLayout(res_tab)
        res_lay.setContentsMargins(10, 10, 10, 10)
        res_lay.setSpacing(10)

        kpi_row = QHBoxLayout()
        self._k_lhv = self._mini_kpi(kpi_row, "LHV", "MJ/kg")
        self._k_afr = self._mini_kpi(kpi_row, "Stoich AFR", "air/kg")
        self._k_rho = self._mini_kpi(kpi_row, "Density", "kg/m³")
        self._k_ene = self._mini_kpi(kpi_row, "Energy", "MJ")
        res_lay.addLayout(kpi_row)

        self._energy_plot = pg.PlotWidget()
        self._energy_plot.setTitle("Energy Contribution by Component (MJ)", color=theme.TEXT_PRIMARY, size="10pt")
        self._energy_plot.showGrid(x=True, y=True, alpha=0.18)
        self._energy_plot.setMaximumHeight(150)
        res_lay.addWidget(self._energy_plot)

        self._usage_box = QPlainTextEdit()
        self._usage_box.setReadOnly(True)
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

        tabs.addTab(res_tab, "Results && How It Can Be Used")
        tabs.addTab(ref_tab, "Reference Fuels && Raw Data")
        right_lay.addWidget(tabs)

        splitter.addWidget(beaker_card)
        splitter.addWidget(right_card)
        splitter.setSizes([420, 580])
        root.addWidget(splitter, stretch=1)

        self._populate_reference_fuels()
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

    def _tick(self) -> None:
        self._beaker.step()

    def _toggle_play(self) -> None:
        self._playing = not self._playing
        self._play_btn.setText("Pause" if self._playing else "Play")
        if self._playing and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()

    def _replay_pour(self) -> None:
        if self._beaker._result is not None:
            self._beaker.set_result(self._beaker._result, animate_pour=True)
            if self._playing:
                self._timer.start()

    def run_experiment(self) -> None:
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
        self._on_status("Running Rust fuel & beaker blend analysis...")

        def ok(res: dict[str, Any]) -> None:
            supported = res["status"] == "supported"
            set_badge(
                self._status_badge,
                "FUEL BLEND" if supported else "MASS ONLY",
                "BadgeSuccess" if supported else "BadgeWarning",
            )
            self._beaker.set_result(res, animate_pour=True)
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
                "=== HOW THIS RESULT CAN BE USED (PRELIMINARY SIZING) ===",
                f"1. Energy Budgeting: {res['total_mass_kg']:.3f} kg (~{vol_l:.3f} L ideal) carries {e_mj:.2f} MJ ({e_kwh:.2f} kWh thermal) at {lhv:.2f} MJ/kg LHV.",
                f"2. Air/Oxidizer Sizing: Complete theoretical oxidation requires {afr:.2f} kg dry air per kg of blend ({res['stoich_o2_kg_per_kg']:.3f} kg O2/kg) before excess-air margin.",
                "3. Blend Trade-off Screening: Compare oxygenate/water dilution directly (water lowers LHV proportionally without changing theoretical O2 per kg of pure fuel).",
            ]
        else:
            missing = ", ".join(res.get("unsupported_formulas", []))
            lines += [
                "=== HOW THIS RESULT CAN BE USED ===",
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
