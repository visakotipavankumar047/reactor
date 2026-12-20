"""Lightweight original line icons for the native application navigation."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def navigation_icon(name: str, color: str) -> QIcon:
    pixmap = QPixmap(44, 44)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.55, Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))

    def path(*points: tuple[float, float]) -> None:
        shape = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            shape.lineTo(QPointF(*point))
        painter.drawPath(shape)

    def dot(x: float, y: float, radius: float = 2.4) -> None:
        painter.drawEllipse(QPointF(x, y), radius, radius)

    if name == "dashboard":
        for x, y, w, h in ((3, 3, 7, 6), (12, 3, 7, 10), (3, 11, 7, 8), (12, 15, 7, 4)):
            painter.drawRoundedRect(QRectF(x, y, w, h), 1.5, 1.5)
    elif name == "explore":
        dot(9, 9, 5.5)
        path((13, 13), (19, 19))
        dot(9, 9, 1.0)
    elif name == "molecule":
        path((11, 5), (5, 9), (5, 15), (11, 19), (17, 15), (17, 9), (11, 5))
        path((5, 9), (11, 13), (17, 9))
        path((11, 13), (11, 19))
        dot(11, 5, 1.4)
    elif name == "calculator":
        painter.drawRoundedRect(QRectF(4, 2.5, 14, 17), 2, 2)
        path((7, 7), (15, 7))
        for x, y in ((8, 11), (14, 11), (8, 15.5), (14, 15.5)):
            dot(x, y, 0.6)
    elif name == "fuel":
        path((7, 3), (15, 3))
        path((9, 3), (9, 8), (4.5, 17), (5.5, 19), (16.5, 19), (17.5, 17), (13, 8), (13, 3))
        path((7, 13), (15, 13))
        dot(11, 16.5, 0.8)
    elif name == "prediction":
        path((3, 17), (7, 12), (11, 14), (17, 5))
        dot(17, 5, 1.6)
        path((3, 4), (3, 19), (19, 19))
    elif name == "evaluation":
        path((3, 3), (3, 19), (19, 19))
        painter.drawRoundedRect(QRectF(6, 12, 3, 5), 0.5, 0.5)
        painter.drawRoundedRect(QRectF(11, 8, 3, 9), 0.5, 0.5)
        painter.drawRoundedRect(QRectF(16, 4, 3, 13), 0.5, 0.5)
    elif name == "history":
        dot(11, 11, 8)
        path((11, 6), (11, 11), (15, 13))
    elif name == "collapse":
        painter.drawRoundedRect(QRectF(3, 4, 16, 14), 2, 2)
        path((8, 4), (8, 18))
        path((14, 8), (11, 11), (14, 14))
    elif name == "expand":
        painter.drawRoundedRect(QRectF(3, 4, 16, 14), 2, 2)
        path((8, 4), (8, 18))
        path((11, 8), (14, 11), (11, 14))
    painter.end()
    return QIcon(pixmap)
