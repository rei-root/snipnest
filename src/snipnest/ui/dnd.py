"""Поддержка drag-and-drop: ссылка из браузера или файл с диска."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QWidget

__all__ = ["DropTargetMixin", "extract_local_paths", "extract_url"]

_URL_PREFIXES = ("http://", "https://")


def extract_url(mime: QMimeData) -> str:
    """Достать первую ссылку из данных перетаскивания."""
    for handle in mime.urls():
        text = handle.toString()
        if text.startswith(_URL_PREFIXES):
            return text
    candidate = mime.text().strip()
    if candidate.startswith(_URL_PREFIXES):
        return candidate
    return ""


def extract_local_paths(mime: QMimeData) -> list[Path]:
    """Достать файлы, перетащенные из файлового менеджера."""
    paths: list[Path] = []
    for handle in mime.urls():
        if handle.isLocalFile():
            paths.append(Path(handle.toLocalFile()))
    return paths


class DropTargetMixin:
    """Приём ссылки из браузера и файлов с диска.

    Подмешивается в окно: обработчики Qt обязаны называться как в Qt.
    """

    def _accept_dropped_link(self, url: str) -> None:
        """Показать, что ссылка принята. Переопределяется в окне."""

    def _accept_dropped_files(self, paths: list[Path]) -> None:
        """Принять перетащенные файлы. Переопределяется в окне."""

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Принять перетаскивание ссылки из браузера или файла с диска."""
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        """Вставить перетащенную ссылку в поле или принять файлы."""
        files = extract_local_paths(event.mimeData())
        if files:
            self._accept_dropped_files(files)
            event.acceptProposedAction()
            return
        url = extract_url(event.mimeData())
        if not url:
            return
        self._accept_dropped_link(url)
        event.acceptProposedAction()


_ = QWidget
