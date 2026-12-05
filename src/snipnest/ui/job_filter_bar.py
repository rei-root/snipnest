"""Панель отбора строк списка загрузок: фильтр, поиск и счётчик.

Отбор живёт отдельным виджетом, а не внутри панели загрузок: так правила
отбора не путаются с правилами показа строк, а панель не растёт.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QWidget,
)

from .job_view import FILTER_ALL, FILTER_CHOICES

__all__ = ["JobFilterBar", "COUNTER_FORMAT"]

#: Подпись счётчика: сколько строк показано из скольких.
COUNTER_FORMAT = "показано {shown} из {total}"


class JobFilterBar(QWidget):
    """Фильтр по состоянию, поиск по ссылке и счётчик показанных строк."""

    #: Выбран фильтр: значение из FILTER_CHOICES.
    filter_changed = Signal(str)
    #: Изменилась подстрока поиска.
    search_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.filter_combo = QComboBox(self)
        for value, label in FILTER_CHOICES:
            self.filter_combo.addItem(label, value)
        self.filter_combo.setToolTip("Показывать загрузки одного вида")
        layout.addWidget(self.filter_combo)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Поиск по ссылке")
        self.search_edit.setClearButtonEnabled(True)
        layout.addWidget(self.search_edit, 1)

        self.counter_label = QLabel(COUNTER_FORMAT.format(shown=0, total=0), self)
        self.counter_label.setToolTip("Сколько загрузок показано и сколько всего в списке")
        layout.addWidget(self.counter_label)

        self.filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        self.search_edit.textChanged.connect(self._on_search_changed)

    def filter_mode(self) -> str:
        """Выбранный фильтр."""
        value = self.filter_combo.currentData()
        return str(value) if value else FILTER_ALL

    def search(self) -> str:
        """Подстрока поиска в ссылке."""
        return self.search_edit.text()

    def set_counts(self, shown: int, total: int) -> None:
        """Обновить счётчик «показано N из M»."""
        self.counter_label.setText(COUNTER_FORMAT.format(shown=shown, total=total))

    def _on_filter_changed(self, _index: int) -> None:
        """Фильтр изменился."""
        self.filter_changed.emit(self.filter_mode())

    def _on_search_changed(self, text: str) -> None:
        """Поиск изменился."""
        self.search_changed.emit(text)
