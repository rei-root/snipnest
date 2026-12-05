"""Панель списка загрузок: строки со ссылкой, состоянием и прогрессом."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    Property,
    QAbstractAnimation,
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..jobs import DownloadJob, JobState
from .files_list import FilesList
from .job_filter_bar import JobFilterBar
from .job_view import SORTABLE_COLUMNS, ListView
from .models import JobRow, is_bot_check_error

__all__ = ["JobsPanel"]

_COLUMNS = ("Ссылка", "Состояние", "Прогресс", "Скорость", "Файлы", "Итог")

#: Длительность появления новой строки.
ROW_FADE_DURATION_MS = 180

#: Подсказка на пустой вкладке: что делать дальше.
EMPTY_HINT = "Пока пусто: вставьте или перетащите ссылку — здесь появится список загрузок."


class _RowFade(QObject):
    """Прозрачность текста новой строки: растёт от нуля до единицы."""

    value_changed = Signal(float)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._value = 0.0

    def _get_value(self) -> float:
        return self._value

    def set_opacity(self, value: float) -> None:
        """Задать прозрачность текста строки."""
        self._value = value
        self.value_changed.emit(value)

    @property
    def opacity(self) -> float:
        """Текущая прозрачность текста строки."""
        return self._value

    value = Property(float, _get_value, set_opacity)


class JobsPanel(QWidget):
    """Список загрузок с прогрессом, скоростью, файлами и итогом.

    Строки списка можно сортировать по заголовку и отбирать фильтром и
    поиском. Порядок строк таблицы и порядок загрузок связаны по
    идентификатору загрузки, поэтому отбор и сортировка не разъезжают
    выбор строки и действия над ней.
    """

    #: Выбор изменился: несёт идентификатор загрузки или None.
    selection_changed = Signal(object)

    def __init__(
        self,
        on_cancel: Callable[[str], None],
        on_retry: Callable[[str], None],
        parent: QWidget | None = None,
        *,
        on_cancel_all: Callable[[list[str]], None] | None = None,
        on_retry_failed: Callable[[list[str]], None] | None = None,
        on_open_folder: Callable[[str], None] | None = None,
        on_message: Callable[[str], None] | None = None,
        on_cookies: Callable[[], None] | None = None,
        on_show_log: Callable[[], None] | None = None,
        on_components: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_cancel = on_cancel
        self._on_retry = on_retry
        self._on_cancel_all = on_cancel_all or (lambda job_ids: None)
        self._on_retry_failed = on_retry_failed or (lambda job_ids: None)
        self._on_open_folder = on_open_folder or (lambda folder: None)
        self._on_message = on_message or (lambda text: None)
        self._on_cookies = on_cookies or (lambda: None)
        self._on_show_log = on_show_log or (lambda: None)
        self._on_components = on_components or (lambda: None)
        self._rows: dict[str, JobRow] = {}
        self._order: list[str] = []
        self._display: list[str] = []
        self._view = ListView()
        self._jobs: dict[str, DownloadJob] = {}
        self._fades: dict[str, _RowFade] = {}

        layout = QVBoxLayout(self)

        self._components_label = QLabel("", self)
        layout.addWidget(self._components_label)
        self._components_button = QPushButton("Компоненты…", self)
        self._components_button.clicked.connect(self._on_components)
        self._components_button.setVisible(False)
        layout.addWidget(self._components_button)

        self._empty_hint = QLabel(EMPTY_HINT, self)
        self._empty_hint.setWordWrap(True)
        layout.addWidget(self._empty_hint)

        self._filter_bar = JobFilterBar(self)
        self._filter_bar.filter_changed.connect(self._on_filter_changed)
        self._filter_bar.search_changed.connect(self._on_search_changed)
        layout.addWidget(self._filter_bar)

        self._table = QTableWidget(0, len(_COLUMNS), self)
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for index in range(1, len(_COLUMNS)):
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.ResizeToContents)
        header.sectionClicked.connect(self._on_header_clicked)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table)

        buttons = QHBoxLayout()
        self._cancel_button = QPushButton("Остановить", self)
        self._cancel_button.clicked.connect(self._cancel_selected)
        self._retry_button = QPushButton("Повторить", self)
        self._retry_button.clicked.connect(self._retry_selected)
        self._cancel_all_button = QPushButton("Остановить все", self)
        self._cancel_all_button.clicked.connect(self._cancel_all)
        self._retry_failed_button = QPushButton("Повторить неудачные", self)
        self._retry_failed_button.clicked.connect(self._retry_failed)
        self._remove_done_button = QPushButton("Убрать завершённые", self)
        self._remove_done_button.clicked.connect(self._remove_done)
        self._cookies_button = QPushButton("Настроить cookies YouTube…", self)
        self._cookies_button.clicked.connect(self._on_cookies)
        self._show_log_button = QPushButton("Показать лог", self)
        self._show_log_button.clicked.connect(self._on_show_log)
        buttons.addWidget(self._cancel_button)
        buttons.addWidget(self._retry_button)
        buttons.addWidget(self._cancel_all_button)
        buttons.addWidget(self._retry_failed_button)
        buttons.addWidget(self._remove_done_button)
        buttons.addStretch(1)
        buttons.addWidget(self._cookies_button)
        buttons.addWidget(self._show_log_button)
        layout.addLayout(buttons)

        self._files = FilesList(self)
        self._files.open_folder_button.clicked.connect(self._open_folder)
        layout.addWidget(self._files)

    @property
    def row_count(self) -> int:
        """Сколько загрузок в списке."""
        return len(self._order)

    def job_ids(self) -> list[str]:
        """Идентификаторы загрузок в порядке добавления."""
        return list(self._order)

    def visible_job_ids(self) -> list[str]:
        """Идентификаторы показанных загрузок в порядке показа."""
        return list(self._display)

    def shown_count(self) -> int:
        """Сколько загрузок показано в списке."""
        return len(self._display)

    def sort_by(self, column: str) -> None:
        """Отсортировать список по колонке; повторный клик меняет направление."""
        if column not in SORTABLE_COLUMNS:
            return
        self._view.toggle_sort(column)
        self._apply_view()
        self._show_sort_indicator(column)

    def set_filter(self, mode: str) -> None:
        """Выбрать фильтр списка: все / активные / ошибки / завершённые."""
        index = self._filter_bar.filter_combo.findData(mode)
        if index >= 0:
            self._filter_bar.filter_combo.setCurrentIndex(index)

    def set_search(self, text: str) -> None:
        """Искать загрузки по подстроке в ссылке."""
        self._filter_bar.search_edit.setText(text)

    def row_for(self, job_id: str) -> JobRow | None:
        """Строка загрузки по идентификатору."""
        return self._rows.get(job_id)

    def add_job(self, job: DownloadJob) -> None:
        """Добавить загрузку в список."""
        self._jobs[job.job_id] = job
        self._rows[job.job_id] = JobRow(
            job_id=job.job_id,
            url=job.url,
            destination=job.destination,
        )
        self._order.append(job.job_id)
        previous = list(self._display)
        selected = self.selected_job_id()
        self._refresh_display()
        if self._display != previous:
            self._rebuild_table(selected)
        self._start_row_fade(job.job_id)
        self._refresh_empty_hint()

    def row_opacity(self, job_id: str) -> float:
        """Насколько проявилась строка загрузки: от нуля до единицы."""
        fade = self._fades.get(job_id)
        return fade.opacity if fade is not None else 1.0

    def _start_row_fade(self, job_id: str) -> None:
        """Новая строка появляется плавно: текст проявляется постепенно."""
        fade = _RowFade(self)
        self._fades[job_id] = fade
        fade.value_changed.connect(lambda value: self._apply_row_opacity(job_id, value))
        fade.set_opacity(0.0)

        animation = QPropertyAnimation(fade, b"value", self)
        animation.setDuration(ROW_FADE_DURATION_MS)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)

    def _apply_row_opacity(self, job_id: str, value: float) -> None:
        """Сделать текст строки прозрачнее или плотнее."""
        if job_id not in self._display:
            return
        index = self._display.index(job_id)
        color = QColor(self.palette().color(QPalette.ColorRole.WindowText))
        color.setAlphaF(min(1.0, max(0.0, value)))
        brush = QBrush(color)
        for column in range(len(_COLUMNS)):
            item = self._table.item(index, column)
            if item is not None:
                item.setForeground(brush)

    def update_row(self, job_id: str) -> None:
        """Перерисовать строку по текущему состоянию загрузки."""
        if job_id not in self._rows:
            return
        previous = list(self._display)
        selected = self.selected_job_id()
        self._refresh_display()
        if self._display != previous:
            self._rebuild_table(selected)
            return
        if job_id in self._display:
            self._render_row(job_id)

    def selected_job_id(self) -> str | None:
        """Идентификатор выбранной загрузки."""
        row = self._table.currentRow()
        if row < 0 or row >= len(self._display):
            return None
        return self._display[row]

    def selected_file_names(self) -> list[str]:
        """Имена файлов выбранной загрузки."""
        return self._files.file_names()

    def remove_jobs(self, job_ids: list[str]) -> int:
        """Убрать строки загрузок из списка. Вернуть, сколько убрано."""
        removed = 0
        selected = self.selected_job_id()
        for job_id in job_ids:
            if job_id not in self._order:
                continue
            self._order.remove(job_id)
            self._rows.pop(job_id, None)
            self._jobs.pop(job_id, None)
            fade = self._fades.pop(job_id, None)
            if fade is not None:
                fade.deleteLater()
            removed += 1
        if removed:
            self._refresh_display()
            self._rebuild_table(selected)
            self._update_list_buttons()
        return removed

    def done_job_ids(self) -> list[str]:
        """Загрузки, которые завершились: их можно убрать из списка."""
        return [job_id for job_id in self._order if self._job_state(job_id) is JobState.DONE]

    def cancellable_job_ids(self) -> list[str]:
        """Загрузки, которые ещё можно остановить."""
        return [job_id for job_id in self._order if self._can(job_id, "can_cancel")]

    def retryable_job_ids(self) -> list[str]:
        """Загрузки, которые можно повторить: упавшие и отменённые."""
        return [job_id for job_id in self._order if self._can(job_id, "can_retry")]

    def selected_destination(self) -> str:
        """Папка сохранения выбранной загрузки."""
        job_id = self.selected_job_id()
        if job_id is None:
            return ""
        row = self._rows.get(job_id)
        return row.destination if row is not None else ""

    def rows(self) -> list[JobRow]:
        """Строки списка в порядке показа."""
        return [self._rows[job_id] for job_id in self._order]

    def active_count(self) -> int:
        """Сколько загрузок идёт или ждёт очереди."""
        return sum(
            1
            for job_id in self._order
            if self._job_state(job_id) in (JobState.QUEUED, JobState.RUNNING)
        )

    def running_count(self) -> int:
        """Сколько загрузок идёт прямо сейчас."""
        return sum(1 for job_id in self._order if self._job_state(job_id) is JobState.RUNNING)

    def set_components_status(self, text: str, missing: bool) -> None:
        """Показать состояние компонентов в главном окне."""
        self._components_label.setText(text)
        self._components_button.setVisible(missing)

    def _job_state(self, job_id: str) -> JobState | None:
        """Состояние загрузки по её идентификатору."""
        job = self._jobs.get(job_id)
        return job.state if job is not None else None

    def _can(self, job_id: str, right: str) -> bool:
        """Есть ли у загрузки право на действие."""
        job = self._jobs.get(job_id)
        if job is None:
            return False
        return bool(getattr(job, right)())

    def _render_row(self, job_id: str) -> None:
        row = self._rows[job_id]
        index = self._display.index(job_id)
        values = (
            row.url,
            row.state_cell_label,
            row.progress_cell_label,
            row.speed_label,
            str(len(row.files)),
            row.result_label,
        )
        for column, value in enumerate(values):
            item = self._table.item(index, column)
            if item is None:
                item = QTableWidgetItem()
                self._table.setItem(index, column, item)
            item.setText(value)
            item.setToolTip(row.summary())
        self._table.resizeRowsToContents()
        self._update_buttons()
        self._update_list_buttons()
        self._update_error_actions()
        if self.selected_job_id() == job_id:
            self._refresh_files()

    def _update_buttons(self) -> None:
        """Кнопки «Остановить» и «Повторить» — по выбранной строке."""
        row = self._selected_row()
        job = self._jobs.get(row.job_id) if row is not None else None
        can_cancel = job.can_cancel() if job is not None else False
        can_retry = job.can_retry() if job is not None else False
        self._cancel_button.setEnabled(can_cancel)
        self._retry_button.setEnabled(can_retry)

    def _selected_row(self) -> JobRow | None:
        """Строка выбранной загрузки."""
        job_id = self.selected_job_id()
        return self._rows.get(job_id) if job_id is not None else None

    def _update_error_actions(self) -> None:
        """Действия на упавшей строке: cookies и лог."""
        job_id = self.selected_job_id()
        row = self._rows.get(job_id) if job_id is not None else None
        error = row.error_text if row is not None else ""
        self._cookies_button.setEnabled(bool(error) and is_bot_check_error(error))
        self._show_log_button.setEnabled(row is not None and bool(row.log_lines))

    def _update_list_buttons(self) -> None:
        """Обновить кнопки, которые действуют на весь список."""
        done = len(self.done_job_ids())
        self._cancel_all_button.setEnabled(bool(self.cancellable_job_ids()))
        self._retry_failed_button.setEnabled(bool(self.retryable_job_ids()))
        self._remove_done_button.setEnabled(done > 0)
        self._remove_done_button.setText(
            f"Убрать завершённые ({done})" if done else "Убрать завершённые"
        )

    def _refresh_empty_hint(self) -> None:
        """Показать подсказку, пока загрузок нет."""
        self._empty_hint.setVisible(not self._order)

    def _on_selection_changed(self) -> None:
        """Выбор изменился: обновить файлы и действия упавшей строки."""
        self._refresh_files()
        self._update_buttons()
        self._update_error_actions()
        self.selection_changed.emit(self.selected_job_id())

    def _on_header_clicked(self, index: int) -> None:
        """Клик по заголовку: сортировка по этой колонке."""
        if not 0 <= index < len(_COLUMNS):
            return
        self.sort_by(_COLUMNS[index])

    def _on_filter_changed(self, mode: str) -> None:
        """Фильтр изменился: показать загрузки одного вида."""
        self._view.filter_mode = mode
        self._apply_view()

    def _on_search_changed(self, text: str) -> None:
        """Поиск изменился: оставить загрузки с подстрокой в ссылке."""
        self._view.search = text
        self._apply_view()

    def _show_sort_indicator(self, column: str) -> None:
        """Показать в заголовке, по какой колонке идёт сортировка."""
        header = self._table.horizontalHeader()
        index = _COLUMNS.index(column)
        order = (
            Qt.SortOrder.DescendingOrder if self._view.descending else Qt.SortOrder.AscendingOrder
        )
        header.setSortIndicator(index, order)

    def _refresh_display(self) -> None:
        """Пересчитать, какие загрузки видны и в каком порядке."""
        self._display = self._view.order(self._order, self._rows)

    def _apply_view(self) -> None:
        """Пересчитать отбор и показать строки заново, сохранив выбор."""
        selected = self.selected_job_id()
        self._refresh_display()
        self._rebuild_table(selected)

    def _rebuild_table(self, selected: str | None) -> None:
        """Перестроить таблицу под текущий отбор и порядок строк."""
        self._table.setRowCount(0)
        for job_id in self._display:
            self._table.insertRow(self._table.rowCount())
            self._render_row(job_id)
        if selected is not None and selected in self._display:
            self._table.setCurrentCell(self._display.index(selected), 0)
        self._filter_bar.set_counts(len(self._display), len(self._order))
        self._refresh_empty_hint()
        for job_id in self._display:
            fade = self._fades.get(job_id)
            if fade is not None:
                self._apply_row_opacity(job_id, fade.opacity)

    def _refresh_files(self) -> None:
        """Показать файлы выбранной загрузки."""
        job_id = self.selected_job_id()
        if job_id is None:
            self._files.set_files([])
            return
        row = self._rows.get(job_id)
        if row is None:
            self._files.set_files([])
            return
        self._files.set_files(row.files)

    def _cancel_selected(self) -> None:
        job_id = self.selected_job_id()
        if job_id is not None:
            self._on_cancel(job_id)

    def _retry_selected(self) -> None:
        job_id = self.selected_job_id()
        if job_id is not None:
            self._on_retry(job_id)

    def _cancel_all(self) -> None:
        """Остановить все загрузки, которые ещё можно остановить."""
        job_ids = self.cancellable_job_ids()
        if not job_ids:
            return
        self._on_cancel_all(job_ids)
        self._update_list_buttons()

    def _retry_failed(self) -> None:
        """Повторить упавшие и отменённые загрузки."""
        job_ids = self.retryable_job_ids()
        if not job_ids:
            return
        self._on_retry_failed(job_ids)
        self._update_list_buttons()

    def _remove_done(self) -> None:
        """Убрать из списка завершённые загрузки."""
        job_ids = self.done_job_ids()
        if not job_ids:
            return
        removed = self.remove_jobs(job_ids)
        self._on_message(f"Убрано завершённых загрузок: {removed}")

    def _open_folder(self) -> None:
        """Открыть папку сохранения выбранной загрузки."""
        self._on_open_folder(self.selected_destination())
