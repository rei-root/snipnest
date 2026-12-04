"""Список файлов выбранной загрузки: имена и действия над ними.

Список показывает имена файлов, а полный путь лежит рядом — в подсказке и в
данных элемента. Открыть файл, показать его в файловом менеджере и скопировать
путь можно прямо отсюда.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .files import copy_path, open_path, reveal_in_file_manager

__all__ = ["FilesList"]

#: Подпись кнопки открытия папки сохранения.
OPEN_FOLDER_TITLE = "Открыть папку"


class FilesList(QWidget):
    """Файлы выбранной загрузки: список, контекстное меню, открытие папки."""

    #: Владелец хочет открыть папку сохранения.
    open_folder_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(QLabel("Файлы выбранной загрузки:", self))

        self._list = QListWidget(self)
        self._list.setMinimumHeight(90)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._show_menu)
        self._list.itemDoubleClicked.connect(self._open_item)
        layout.addWidget(self._list)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.open_folder_button = QPushButton(OPEN_FOLDER_TITLE, self)
        buttons.addWidget(self.open_folder_button)
        layout.addLayout(buttons)

    # -- содержимое ----------------------------------------------------------

    def set_files(self, paths: list[str]) -> None:
        """Показать файлы выбранной загрузки."""
        self._list.clear()
        for path in paths:
            item = QListWidgetItem(Path(path).name)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self._list.addItem(item)

    def file_names(self) -> list[str]:
        """Имена файлов в списке."""
        return [self._list.item(index).text() for index in range(self._list.count())]

    def current_path(self) -> str:
        """Полный путь выбранного файла."""
        if self._list.currentRow() < 0:
            return ""
        return self.path_of(self._list.currentItem())

    def path_of(self, item: QListWidgetItem) -> str:
        """Полный путь файла по элементу списка."""
        return str(item.data(Qt.ItemDataRole.UserRole))

    # -- действия ------------------------------------------------------------

    def context_menu(self, path: str) -> QMenu:
        """Меню файла: открыть, показать в файловом менеджере, скопировать путь."""
        menu = QMenu(self._list)
        menu.addAction("Открыть", lambda: open_path(path))
        menu.addAction(
            "Показать в файловом менеджере",
            lambda: reveal_in_file_manager(path),
        )
        menu.addAction("Копировать путь", lambda: copy_path(path))
        return menu

    def open_path(self, path: str) -> bool:
        """Открыть файл приложением по умолчанию."""
        return open_path(path)

    def copy_path(self, path: str) -> None:
        """Скопировать путь файла в буфер обмена."""
        copy_path(path)

    # -- внутреннее ----------------------------------------------------------

    def _open_item(self, item: QListWidgetItem) -> None:
        """Двойной клик по файлу — открыть его."""
        path = self.path_of(item)
        if path:
            open_path(path)

    def _show_menu(self, pos: QPoint) -> None:
        """Показать контекстное меню файла под курсором."""
        item = self._list.itemAt(pos)
        if item is None:
            return
        menu = self.context_menu(self.path_of(item))
        menu.exec(self._list.viewport().mapToGlobal(pos))
