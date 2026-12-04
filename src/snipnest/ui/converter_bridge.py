"""Мост между рабочим потоком конвертации и GUI-потоком Qt.

Рабочий поток никогда не трогает виджеты: он кладёт события в очередь,
а Qt-сигнал переносит их в GUI-поток, где их разбирает панель.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from ..convert.runner import ConversionEvent

__all__ = ["ConversionBridge"]


class ConversionBridge(QObject):
    """Принимает события из рабочих потоков и отдаёт их в GUI-поток."""

    events_ready = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._pending: list[ConversionEvent] = []

    def post(self, event: ConversionEvent) -> None:
        """Вызывается из рабочего потока: записать событие в очередь."""
        with self._lock:
            self._pending.append(event)
        self.events_ready.emit()

    def take_pending(self) -> list[ConversionEvent]:
        """Забрать и очистить накопленные события."""
        with self._lock:
            pending = self._pending
            self._pending = []
        return pending
