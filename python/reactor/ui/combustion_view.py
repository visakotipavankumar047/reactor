"""Illustrative burner flame drawn below the virtual calorimeter vessel."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient,
)


def paint_flame(
    p: QPainter, cx: float, base: float, flame_height: float, flame_width: float,
    phase: float, strength: float,
) -> None:
    """Draw the burner, with flame and glow when the virtual heat source is active."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    shadow = QRadialGradient(QPointF(cx, base + 9), flame_width * 1.1)
    shadow.setColorAt(0.0, QColor(0, 0, 0, 170))
    shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setBrush(shadow)
    p.drawEllipse(QRectF(cx - flame_width, base - 9, flame_width * 2, 30))

    platform = QRectF(cx - flame_width * 0.72, base - 3, flame_width * 1.44, 15)
    metal = QLinearGradient(platform.topLeft(), platform.bottomLeft())
    metal.setColorAt(0.0, QColor("#9ba9aa"))
    metal.setColorAt(0.35, QColor("#45535a"))
    metal.setColorAt(1.0, QColor("#19252c"))
    p.setBrush(metal)
    p.setPen(QPen(QColor("#74878c"), 1.0))
    p.drawRoundedRect(platform, 5, 5)
    if strength <= 0:
        p.restore()
        return

    # Visual intensity responds to source power without claiming a flame temperature.
    scale = 0.36 + 0.64 * math.sqrt(strength)
    flame_height *= scale
    flame_width *= 0.65 + 0.35 * scale
    glow = QRadialGradient(QPointF(cx, base - flame_height * 0.48), flame_height * 0.78)
    glow.setColorAt(0.0, QColor(255, 153, 48, 105))
    glow.setColorAt(0.48, QColor(255, 85, 20, 27))
    glow.setColorAt(1.0, QColor(255, 85, 20, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QRectF(cx - flame_height * 0.78, base - flame_height * 1.26,
                         flame_height * 1.56, flame_height * 1.56))

    # Three independently animated flame silhouettes, with warm outer and blue inner light.
    for scale, phase_offset, colors in (
        (1.0, 0.0, ("#852c20", "#ec6928", "#ffbc55")),
        (0.79, 1.4, ("#d54d20", "#ffad3d", "#fff0a1")),
        (0.47, 2.6, ("#325caf", "#9dddef", "#fff8d9")),
    ):
        flicker = phase * 3.7 + phase_offset
        tall = flame_height * scale * (1.0 + 0.085 * math.sin(flicker * 1.5))
        wide = flame_width * scale * (0.49 + 0.035 * math.cos(flicker))
        sway = wide * 0.28 * math.sin(flicker)
        tip_x = cx + sway
        tip_y = base - tall
        path = QPainterPath(QPointF(cx - wide, base - 2))
        path.cubicTo(cx - wide * 1.22, base - tall * 0.28,
                     cx - wide * 0.2, base - tall * 0.48, tip_x - wide * 0.28, base - tall * 0.75)
        path.cubicTo(tip_x - wide * 0.32, base - tall * 0.86,
                     tip_x + wide * 0.12, tip_y + tall * 0.1, tip_x, tip_y)
        path.cubicTo(tip_x + wide * 0.92, base - tall * 0.72,
                     cx + wide * 0.55, base - tall * 0.45, cx + wide, base - tall * 0.28)
        path.cubicTo(cx + wide * 1.18, base - tall * 0.12,
                     cx + wide * 0.65, base, cx - wide, base - 2)
        path.closeSubpath()
        gradient = QLinearGradient(QPointF(cx, tip_y), QPointF(cx, base))
        gradient.setColorAt(0.0, QColor(colors[0]))
        gradient.setColorAt(0.48, QColor(colors[1]))
        gradient.setColorAt(1.0, QColor(colors[2]))
        p.setBrush(gradient)
        p.drawPath(path)

    # Decorative sparks drift upwards and disappear; they do not represent particles or emissions.
    for i in range(7):
        travel = (phase * 0.16 + i * 0.147) % 1.0
        x = cx + math.sin(phase * 0.75 + i * 1.7) * flame_width * (0.18 + travel * 0.42)
        y = base - flame_height * (0.25 + travel * 0.70)
        p.setBrush(QColor(255, 201, 106, int(145 * (1.0 - travel))))
        radius = 1.1 + (i % 3) * 0.4
        p.drawEllipse(QPointF(x, y), radius, radius)

    p.restore()
