"""Background QThreadPool worker helper so UI stays responsive."""

from __future__ import annotations

import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)
    done = Signal()


class FunctionWorker(QRunnable):
    """Runs a pure callable off the Qt GUI thread and emits queued signals."""

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001 — surface worker errors to UI safely
            detail = f"{type(exc).__name__}: {exc}"
            if not str(exc):
                detail = traceback.format_exc(limit=3).strip()
            try:
                self.signals.failed.emit(detail)
            except RuntimeError:
                return
        else:
            try:
                self.signals.finished.emit(result)
            except RuntimeError:
                return
        finally:
            try:
                self.signals.done.emit()
            except RuntimeError:
                pass


def run_in_background(
    fn: Callable[[], Any],
    on_result: Callable[[Any], None],
    on_error: Callable[[str], None],
    on_done: Callable[[], None] | None = None,
    keepalive: set[WorkerSignals] | None = None,
) -> WorkerSignals:
    worker = FunctionWorker(fn)
    signals = worker.signals
    if keepalive is not None:
        keepalive.add(signals)

    def _cleanup() -> None:
        if keepalive is not None:
            keepalive.discard(signals)
        if on_done is not None:
            on_done()

    signals.finished.connect(on_result)
    signals.failed.connect(on_error)
    signals.done.connect(_cleanup)
    QThreadPool.globalInstance().start(worker)
    return signals
