"""Уведомление о завершении и иконка в трее со счётчиком загрузок.

Уведомление может не появиться вовсе: его показывают настройки системы.
Поэтому в окне строка статуса остаётся, а уведомление дополняет её.
"""

from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QSystemTrayIcon

__all__ = ["Notifier", "NOTIFY_TIMEOUT_MS"]

#: Сколько живёт уведомление, миллисекунды.
NOTIFY_TIMEOUT_MS = 5000


class Notifier:
    """Системное уведомление и иконка в трее.

    Иконка трея и уведомление — одна и та же сущность: сообщение показывается
    только при видимой иконке.
    """

    def __init__(self, icon: QIcon, parent: QObject | None = None) -> None:
        self._tray: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = QSystemTrayIcon(icon, parent)
            self._tray.setToolTip("Активных загрузок: 0")
            self._tray.show()

    @property
    def available(self) -> bool:
        """Есть ли в системе трей с уведомлениями."""
        return self._tray is not None and QSystemTrayIcon.supportsMessages()

    def set_active(self, count: int) -> None:
        """Показать в трее число активных загрузок."""
        if self._tray is None:
            return
        self._tray.setToolTip(f"Активных загрузок: {count}")

    def notify(self, title: str, message: str) -> None:
        """Показать системное уведомление."""
        if self._tray is None or not QSystemTrayIcon.supportsMessages():
            return
        self._tray.showMessage(
            title,
            message,
            QSystemTrayIcon.MessageIcon.Information,
            NOTIFY_TIMEOUT_MS,
        )
