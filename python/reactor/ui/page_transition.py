"""A short outgoing-page transition that keeps the destination interactive."""

from PySide6.QtCore import QPoint, QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, Qt
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QStackedWidget


class AnimatedStack(QStackedWidget):
    def __init__(self) -> None:
        super().__init__()
        self._cover = QLabel(self)
        self._cover.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._cover.setScaledContents(True)
        self._opacity = QGraphicsOpacityEffect(self._cover)
        self._cover.setGraphicsEffect(self._opacity)
        self._cover.hide()
        self._animation: QParallelAnimationGroup | None = None

    def _finish_transition(self) -> None:
        if self._animation is not None:
            self._animation.stop()
            self._animation.deleteLater()
            self._animation = None
        self._cover.hide()
        self._cover.clear()
        self._cover.move(0, 0)
        self._opacity.setOpacity(1.0)

    def switch_to(self, index: int) -> None:
        previous_index = self.currentIndex()
        if previous_index == index:
            return
        self._finish_transition()

        # VTK lives in a native OpenGL widget. Keep that page outside screenshot compositing.
        if index == 2 or previous_index == 2 or not self.isVisible() or self.currentWidget() is None:
            self.setCurrentIndex(index)
            return

        snapshot = self.currentWidget().grab()
        self.setCurrentIndex(index)
        if snapshot.isNull():
            return

        self._cover.setPixmap(snapshot)
        self._cover.setGeometry(self.rect())
        self._cover.raise_()
        self._cover.show()
        direction = -1 if index > previous_index else 1
        fade = QPropertyAnimation(self._opacity, b"opacity")
        fade.setDuration(210)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        slide = QPropertyAnimation(self._cover, b"pos")
        slide.setDuration(210)
        slide.setStartValue(QPoint(0, 0))
        slide.setEndValue(QPoint(direction * 18, 0))
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group = QParallelAnimationGroup(self)
        group.addAnimation(fade)
        group.addAnimation(slide)
        group.finished.connect(self._finish_transition)
        self._animation = group
        group.start()

    def resizeEvent(self, event) -> None:
        if getattr(self, "_animation", None):
            self._finish_transition()
        super().resizeEvent(event)
