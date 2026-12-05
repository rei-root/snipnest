"""Сворачиваемая область лога вывода исполнителя.

Каждая строка лога помнит время и загрузку, к которой относится: по метке
владелец видит, чья это строка. Лог можно показать целиком или по одной
загрузке, скопировать в буфер и сохранить в файл.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .logbuffer import LogEntry, timestamp

__all__ = ["LogArea", "SCOPE_ALL", "SCOPE_SELECTED"]

#: Длительность сворачивания и разворачивания лога.
ANIMATION_DURATION_MS = 150

#: Показать лог всех загрузок.
SCOPE_ALL = "все"
#: Показать лог только выбранной загрузки.
SCOPE_SELECTED = "выбранная"

#: Подписи переключателя области лога.
SCOPE_CHOICES: tuple[tuple[str, str], ...] = (
    (SCOPE_ALL, "Все загрузки"),
    (SCOPE_SELECTED, "Только выбранная загрузка"),
)

#: Фильтр файла для сохранения лога.
SAVE_FILTER = "Текстовые файлы (*.txt);;Все файлы (*)"


class LogArea(QWidget):
    """Лог с метками времени, пометкой загрузки и кнопками работы с текстом."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        header = QHBoxLayout()
        self._title = QLabel("Лог", self)
        header.addWidget(self._title)
        self.scope_combo = QComboBox(self)
        for value, label in SCOPE_CHOICES:
            self.scope_combo.addItem(label, value)
        self.scope_combo.setToolTip("Показывать лог всех загрузок или только выбранной")
        header.addWidget(self.scope_combo)
        header.addStretch(1)
        self.clear_button = QPushButton("Очистить", self)
        self.clear_button.setToolTip("Очистить текст лога")
        self.copy_button = QPushButton("Копировать", self)
        self.copy_button.setToolTip("Скопировать лог в буфер обмена")
        self.save_button = QPushButton("Сохранить в файл…", self)
        self.save_button.setToolTip("Сохранить лог в файл")
        header.addWidget(self.clear_button)
        header.addWidget(self.copy_button)
        header.addWidget(self.save_button)
        self.toggle_button = QToolButton(self)
        self.toggle_button.setText("Свернуть")
        self.toggle_button.setCheckable(True)
        self.toggle_button.setChecked(True)
        header.addWidget(self.toggle_button)
        layout.addLayout(header)

        self.view = QTextEdit(self)
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.view)

        self._entries: list[LogEntry] = []
        self._selected_job: str | None = None
        self._expanded = True
        self._expanded_height = 0
        self._max_height = self.view.maximumHeight()
        self._animation = QPropertyAnimation(self.view, b"maximumHeight", self)
        self._animation.finished.connect(self._on_animation_finished)

        self.scope_combo.currentIndexChanged.connect(self._on_scope_changed)
        self.clear_button.clicked.connect(self.clear)
        self.copy_button.clicked.connect(self.copy_to_clipboard)
        self.save_button.clicked.connect(self.choose_file_and_save)

    @property
    def title(self) -> str:
        """Название области лога."""
        return self._title.text()

    @property
    def text(self) -> str:
        """Видимый лог: все строки или строки выбранной загрузки."""
        return self.view.toPlainText()

    @property
    def expanded(self) -> bool:
        """Развёрнута ли область лога."""
        return self._expanded

    @property
    def entries(self) -> list[LogEntry]:
        """Все накопленные строки лога."""
        return list(self._entries)

    @property
    def scope(self) -> str:
        """Что показывает лог: все загрузки или только выбранная."""
        value = self.scope_combo.currentData()
        return str(value) if value else SCOPE_ALL

    def append(self, line: str, job_id: str | None = None, label: str = "") -> None:
        """Дописать строку в лог с меткой времени и пометкой загрузки."""
        entry = LogEntry(time=timestamp(), text=line, job_id=job_id, label=label)
        self._entries.append(entry)
        if self._shows(entry):
            self.view.append(entry.line())

    def set_selected_job(self, job_id: str | None) -> None:
        """Запомнить выбранную загрузку: по ней лог показывается по одной."""
        if self._selected_job == job_id:
            return
        self._selected_job = job_id
        if self.scope == SCOPE_SELECTED:
            self._render()

    def clear(self) -> None:
        """Очистить текст лога: загрузки от этого не меняются."""
        self._entries.clear()
        self.view.clear()

    def copy_to_clipboard(self) -> None:
        """Скопировать видимый лог в буфер обмена."""
        QApplication.clipboard().setText(self.text)

    def choose_file_and_save(self) -> str:
        """Спросить имя файла и сохранить в него видимый лог."""
        name, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить лог",
            f"snipnest-log-{datetime.now():%Y-%m-%d}.txt",
            SAVE_FILTER,
        )
        if not name:
            return ""
        self.save_to_file(name)
        return name

    def save_to_file(self, path: str | Path) -> None:
        """Записать видимый лог в файл."""
        Path(path).write_text(self.text, encoding="utf-8")

    def is_animating(self) -> bool:
        """Идёт ли сейчас анимация сворачивания или разворачивания."""
        return self._animation.state() == QAbstractAnimation.State.Running

    # -- внутреннее ---------------------------------------------------------

    def _shows(self, entry: LogEntry) -> bool:
        """Показывается ли строка при текущем отборе."""
        if self.scope == SCOPE_ALL:
            return True
        return entry.belongs_to(self._selected_job)

    def _visible_entries(self) -> list[LogEntry]:
        """Строки лога, которые видны при текущем отборе."""
        return [entry for entry in self._entries if self._shows(entry)]

    def _render(self) -> None:
        """Показать видимые строки лога заново."""
        self.view.setPlainText("\n".join(entry.line() for entry in self._visible_entries()))

    def _on_scope_changed(self, _index: int) -> None:
        """Отбор изменился: показать нужные строки."""
        self._render()

    def set_expanded(self, expanded: bool) -> None:
        """Развернуть или свернуть область лога.

        Сворачивание и разворачивание идут анимацией: высота области меняется
        плавно, а не рывком.
        """
        if self._expanded == expanded and not self.is_animating():
            return
        self._expanded = expanded
        self._animation.stop()

        if expanded:
            self.view.setVisible(True)
            start = 0
            target = max(self._expanded_height, 1)
        else:
            self._expanded_height = max(self.view.height(), 1)
            start = max(self.view.height(), 1)
            target = 0

        self._animation.setDuration(ANIMATION_DURATION_MS)
        self._animation.setStartValue(start)
        self._animation.setEndValue(target)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.start()

    def _on_animation_finished(self) -> None:
        """Анимация закончилась: доводим вид области до конца."""
        if self._expanded:
            self.view.setMaximumHeight(self._max_height)
        else:
            self.view.setMaximumHeight(0)
            self.view.setVisible(False)
        self.toggle_button.setText("Свернуть" if self._expanded else "Развернуть")
