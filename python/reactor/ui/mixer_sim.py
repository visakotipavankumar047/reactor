"""Lightweight native QPainter animation illustrating nonreactive stream mixing."""

from __future__ import annotations

import math
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from reactor.ui import theme

STREAM_COLORS = [
    QColor(theme.ACCENT_CYAN),  # cyan
    QColor(theme.ACCENT_VIOLET),  # violet
    QColor("#34D399"),  # emerald
    QColor("#FBBF24"),  # amber
    QColor("#F472B6"),  # rose
]


def _blend_colors(inlet_totals: list[float]) -> QColor:
    total = sum(inlet_totals)
    if total <= 0.0:
        return QColor("#475569")
    r = g = b = 0.0
    for i, m in enumerate(inlet_totals):
        c = STREAM_COLORS[i % len(STREAM_COLORS)]
        w = m / total
        r += c.red() * w
        g += c.green() * w
        b += c.blue() * w
    return QColor(int(r), int(g), int(b))


class _MixingCanvas(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(165)
        self._phase = 0.0
        self._inlets: list[dict[str, Any]] = []
        self._result: dict[str, Any] | None = None
        self._t_mix_k: float | None = None

    def set_state(self, inlets: list[dict[str, Any]], result: dict[str, Any], t_mix_k: float | None) -> None:
        self._inlets = inlets
        self._result = result
        self._t_mix_k = t_mix_k
        self.update()

    def advance(self) -> None:
        self._phase = (self._phase + 0.09) % (2.0 * math.pi * 100.0)
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        p.fillRect(self.rect(), QColor(theme.BG_ELEVATED))

        if not self._result or not self._inlets:
            p.setPen(QColor(theme.TEXT_MUTED))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Click 'Solve in Rust' to animate nonreactive mixing.")
            return

        tank_w = min(170.0, w * 0.28)
        tank_h = min(132.0, h * 0.66)
        tank_x = w * 0.50 - tank_w * 0.50
        tank_y = h * 0.50 - tank_h * 0.50
        tank = QRectF(tank_x, tank_y, tank_w, tank_h)

        inlet_totals = [sum(s["flows"]) for s in self._inlets]
        total_out = float(self._result["total_outlet_kg_s"])
        blend = _blend_colors(inlet_totals)

        # Draw inlet pipes + animated flow particles
        n = len(self._inlets)
        left_x = 18.0
        for idx, (stream, flow) in enumerate(zip(self._inlets, inlet_totals)):
            frac_y = (idx + 1) / (n + 1)
            y = tank_y + tank_h * frac_y
            col = STREAM_COLORS[idx % len(STREAM_COLORS)]
            pen = QPen(QColor("#2D3748"), 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(left_x + 92, y), QPointF(tank_x, y))

            # Animated flowing droplets proportional to flow
            if flow > 0.0:
                speed = 0.8 + min(2.0, flow / max(total_out, 1e-9) * 3.0)
                span = tank_x - (left_x + 92)
                for k in range(4):
                    t = (self._phase * 0.22 * speed + k * 0.25) % 1.0
                    px = (left_x + 92) + span * t
                    p.setBrush(col)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(px, y), 4.0, 4.0)

            p.setPen(col)
            p.setFont(QFont(theme.MONO_FONT_FAMILY, 9))
            lbl = f"S{idx + 1}: {flow:.2f} kg/s\n{stream['temperature_k']:.2f} K"
            p.drawText(QRectF(left_x - 8, y - 18, 96, 36), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, lbl)

        # Draw outlet pipe + animated blended flow
        out_y = tank_y + tank_h * 0.50
        out_start = tank_x + tank_w
        out_end = w - 132.0
        if out_end > out_start + 16:
            p.setPen(QPen(QColor("#2D3748"), 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(out_start, out_y), QPointF(out_end, out_y))
            if total_out > 0.0:
                for k in range(4):
                    t = (self._phase * 0.30 + k * 0.25) % 1.0
                    px = out_start + (out_end - out_start) * t
                    p.setBrush(blend)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(px, out_y), 4.5, 4.5)

        # Draw vessel shell + liquid level + swirling highlight
        fill_frac = 0.72 if total_out > 0.0 else 0.12
        liq_h = tank_h * fill_frac
        liq_rect = QRectF(tank_x + 3, tank_y + tank_h - liq_h - 3, tank_w - 6, liq_h)

        grad = QLinearGradient(liq_rect.topLeft(), liq_rect.bottomRight())
        grad.setColorAt(0.0, blend.lighter(115))
        grad.setColorAt(1.0, blend.darker(135))
        clip = QPainterPath()
        clip.addRoundedRect(tank.adjusted(2, 2, -2, -2), 14, 14)
        p.save()
        p.setClipPath(clip)
        p.fillRect(liq_rect, grad)

        # Gentle animated wave on liquid surface
        if total_out > 0.0:
            wave = QPainterPath()
            sy = liq_rect.top()
            wave.moveTo(tank_x, sy)
            for s in range(0, 17):
                wx = tank_x + tank_w * (s / 16.0)
                wy = sy + math.sin(self._phase * 1.4 + s * 0.55) * 3.5
                wave.lineTo(wx, wy)
            p.setPen(QPen(QColor(255, 255, 255, 90), 2.0))
            p.drawPath(wave)

            # Subtle stirring arcs inside vessel
            cx, cy = tank.center().x(), liq_rect.center().y()
            for k in range(3):
                ang = self._phase * 1.8 + k * (2.0 * math.pi / 3.0)
                px = cx + math.cos(ang) * (tank_w * 0.24)
                py = cy + math.sin(ang) * (liq_h * 0.18)
                p.setBrush(STREAM_COLORS[k % min(len(STREAM_COLORS), max(1, n))])
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(px, py), 3.5, 3.5)
        p.restore()

        p.setPen(QPen(QColor("#64748B"), 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(tank, 14, 14)

        p.setPen(QColor(theme.TEXT_PRIMARY))
        p.setFont(QFont(theme.UI_FONT_FAMILY, 9, QFont.Weight.DemiBold))
        p.drawText(QRectF(tank_x, tank_y - 22, tank_w, 18), Qt.AlignmentFlag.AlignCenter, "Ideal Mixer (Nonreactive)")

        # Outlet readout
        p.setPen(blend.lighter(125))
        p.setFont(QFont(theme.MONO_FONT_FAMILY, 9))
        t_txt = f"{self._t_mix_k:.2f} K" if self._t_mix_k is not None else "—"
        out_txt = f"OUT: {total_out:.2f} kg/s\nT_mix*: {t_txt}\nR: {self._result['residual_kg_s']:.1e}"
        p.drawText(QRectF(out_end + 8, out_y - 26, 120, 54), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, out_txt)


class MixingSimulationWidget(QWidget):
    """Interactive visual mixing simulation driven strictly by real Rust balance outputs."""

    def __init__(self) -> None:
        super().__init__()
        self._playing = True
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        hdr = QHBoxLayout()
        title = QLabel("Live Mixing Simulation (Nonreactive)")
        title.setObjectName("SectionTitle")
        self._play_btn = QPushButton("Pause")
        self._play_btn.clicked.connect(self._toggle_play)
        hdr.addWidget(title)
        hdr.addStretch(1)
        hdr.addWidget(self._play_btn)
        layout.addLayout(hdr)

        self._canvas = _MixingCanvas()
        layout.addWidget(self._canvas)

        self._explain = QLabel("Run the solver to see how inlet streams combine, mass is conserved, and ideal temperature blends.")
        self._explain.setObjectName("Muted")
        self._explain.setWordWrap(True)
        layout.addWidget(self._explain)

    def _on_tick(self) -> None:
        self._canvas.advance()

    def _toggle_play(self) -> None:
        self._playing = not self._playing
        self._play_btn.setText("Pause" if self._playing else "Play")
        if self._playing and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()

    def update_simulation(self, inlets: list[dict[str, Any]], result: dict[str, Any]) -> None:
        totals = [sum(s["flows"]) for s in inlets]
        total_out = float(result["total_outlet_kg_s"])
        t_mix_k = None
        if total_out > 0.0:
            t_mix_k = sum(m * s["temperature_k"] for m, s in zip(totals, inlets)) / total_out

        self._canvas.set_state(inlets, result, t_mix_k)
        if self._playing:
            self._timer.start()

        names = result["component_names"]
        fracs = result["mass_fractions"]
        if fracs is None:
            comp_txt = "composition undefined (total flow = 0 kg/s)"
        else:
            comp_txt = ", ".join(f"{n}: {w * 100:.1f}%" for n, w in zip(names, fracs))

        in_parts = " + ".join(f"S{i+1} ({m:.2f} kg/s)" for i, m in enumerate(totals))
        t_note = f" | *T_mix ≈ {t_mix_k:.2f} K (equal-Cp ideal estimate)" if t_mix_k is not None else ""
        self._explain.setText(
            f"What happened: {in_parts} → Outlet {total_out:.2f} kg/s [{comp_txt}] · Residual {result['residual_kg_s']:.1e} kg/s ({result['status'].upper()}){t_note}. "
            "Assumes nonreactive mixing only — does NOT predict chemical reactions, heat of mixing, or physical safety."
        )

    def showEvent(self, event: Any) -> None:  # noqa: N802
        if self._playing and self._canvas._result is not None:
            self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event: Any) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)
