"""Поле ссылки: одна строка, но вставка принимает несколько ссылок.

Поле остаётся однострочным — список загрузок не превращается в редактор.
Но вставить из буфера можно сразу несколько ссылок (по переводу строки или
пробелу): тогда они уходят в очередь по одной, а в поле попадает только одна.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QLineEdit

__all__ = ["LinkEdit", "split_links"]


def split_links(text: str) -> list[str]:
    """Ссылки из текста: по переводу строки и пробелу."""
    return [chunk for chunk in text.split() if chunk]


class LinkEdit(QLineEdit):
    """Поле ссылки, принимающее вставку нескольких ссылок."""

    #: Вставлено сразу несколько ссылок — их надо поставить в очередь.
    links_pasted = Signal(list)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Перехватить вставку: несколько ссылок — в очередь, одна — в поле."""
        if event.matches(QKeySequence.StandardKey.Paste):
            links = split_links(QGuiApplication.clipboard().text())
            if len(links) > 1:
                self.links_pasted.emit(links)
                event.accept()
                return
        super().keyPressEvent(event)
