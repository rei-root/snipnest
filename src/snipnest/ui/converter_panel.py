"""Вкладка конвертера: список файлов, параметры, запуск и отмена.

Панель ничего не знает про ffmpeg: она собирает планы конвертации и отдаёт
их исполнителям в отдельных потоках. Результат приходит событиями.
"""

from __future__ import annotations

import dataclasses
import os
import threading
from collections.abc import Iterable
from pathlib import Path

from PySide6.QtCore import QRunnable, Qt, QThreadPool
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..binaries import find_ffmpeg, find_ffprobe
from ..components.vulkan import vulkan_available, vulkan_missing_message
from ..convert.metadata import read_metadata
from ..convert.plan import (
    ConversionPlan,
    conversion_supported,
    resolve_output_path,
    unsupported_reason,
    uses_ffmpeg,
)
from ..convert.probe import MediaInfo, probe_media
from ..convert.runner import (
    ConversionEvent,
    ConversionEventKind,
    ConversionRunner,
    overall_percent,
    progress_label,
)
from ..convert.targets import MediaKind, detect_kind
from ..convert.upscale import ENGINES, engine_missing_message, find_engine_binary
from ..settings import Settings
from .converter_bridge import ConversionBridge
from .converter_options import ConverterOptionsWidget
from .files import open_path

__all__ = ["ConverterPanel"]

_COLUMNS = ("Файл", "Тип", "Свойства", "Вес", "Результат", "Состояние")

_KIND_LABELS = {
    MediaKind.IMAGE: "фото",
    MediaKind.AUDIO: "звук",
    MediaKind.VIDEO: "видео",
}


def _human_size(size: int) -> str:
    """Вес файла по-человечески: «2,1 МБ»."""
    if size <= 0:
        return "—"
    value = float(size)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if value < 1024 or unit == "ГБ":
            return f"{value:.0f} {unit}" if unit == "Б" else f"{value:.1f} {unit}"
        value /= 1024
    return ""


@dataclasses.dataclass
class _Row:
    """Строка списка файлов."""

    source: Path
    kind: MediaKind
    info: MediaInfo
    status: str = "готов"
    output: str = ""
    percent: float = 0.0


class _ProbeTask(QRunnable):
    """Читает свойства файла в отдельном потоке."""

    def __init__(
        self,
        job_id: str,
        path: Path,
        ffprobe_path: str | None,
        bridge: ConversionBridge,
    ) -> None:
        super().__init__()
        self._job_id = job_id
        self._path = path
        self._ffprobe_path = ffprobe_path
        self._bridge = bridge

    def run(self) -> None:
        """Прочитать свойства и сообщить о них."""
        info = probe_media(self._path, self._ffprobe_path)
        self._bridge.post(ConversionEvent(ConversionEventKind.PROBED, self._job_id, info=info))


class _ConvertTask(QRunnable):
    """Переводит один файл в отдельном потоке."""

    def __init__(
        self,
        job_id: str,
        plan: ConversionPlan,
        ffmpeg_path: str | None,
        bridge: ConversionBridge,
        runners: set[ConversionRunner],
        lock: threading.Lock,
        engine_threads: int = 1,
    ) -> None:
        super().__init__()
        self._job_id = job_id
        self._plan = plan
        self._ffmpeg_path = ffmpeg_path
        self._bridge = bridge
        self._runners = runners
        self._lock = lock
        self._engine_threads = engine_threads

    def run(self) -> None:
        """Перевести файл и убрать исполнителя из списка."""
        runner = ConversionRunner(self._ffmpeg_path, self._bridge.post, self._engine_threads)
        with self._lock:
            self._runners.add(runner)
        try:
            runner.run(self._job_id, self._plan)
        finally:
            with self._lock:
                self._runners.discard(runner)


class ConverterPanel(QWidget):
    """Список файлов, параметры конвертации, запуск и отмена."""

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._bridge = ConversionBridge(self)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(max(1, settings.converter_parallel))
        self._rows: list[_Row] = []
        self._ids: dict[str, int] = {}
        self._counter = 0
        self._lock = threading.Lock()
        self._runners: set[ConversionRunner] = set()
        self._planned = 0
        self._finished = 0

        layout = QVBoxLayout(self)

        buttons = QHBoxLayout()
        self._add_files_button = QPushButton("Добавить файлы…", self)
        self._add_files_button.clicked.connect(self._choose_files)
        self._add_folder_button = QPushButton("Добавить папку…", self)
        self._add_folder_button.clicked.connect(self._choose_folder)
        self._remove_button = QPushButton("Убрать выбранные", self)
        self._remove_button.clicked.connect(self.remove_selected)
        self._clear_button = QPushButton("Очистить", self)
        self._clear_button.clicked.connect(self.clear)
        self._parameters_button = QToolButton(self)
        self._parameters_button.setText("Параметры")
        self._parameters_button.setCheckable(True)
        self._parameters_button.setChecked(True)
        self._parameters_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._parameters_button.toggled.connect(self._on_parameters_toggled)
        self._start_button = QPushButton("Конвертировать", self)
        self._start_button.clicked.connect(self.start)
        self._cancel_button = QPushButton("Отмена", self)
        self._cancel_button.clicked.connect(self.cancel)
        for button in (
            self._add_files_button,
            self._add_folder_button,
            self._remove_button,
            self._clear_button,
            self._parameters_button,
        ):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self._start_button)
        buttons.addWidget(self._cancel_button)
        layout.addLayout(buttons)

        self._table = QTableWidget(0, len(_COLUMNS), self)
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.setMinimumHeight(140)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for index in range(1, len(_COLUMNS)):
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._table, 1)

        self._options = ConverterOptionsWidget(self)
        self._options.load_from_settings(settings)
        self._options.take_metadata_requested.connect(self._take_metadata)
        self._options_scroll = QScrollArea(self)
        self._options_scroll.setWidgetResizable(True)
        self._options_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._options_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._options_scroll.setWidget(self._options)
        layout.addWidget(self._options_scroll, 1)

        self._hint = QLabel("Добавьте файлы — появятся настройки под их тип.", self)
        self._hint.setWordWrap(True)
        layout.addWidget(self._hint)

        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Папка результата:", self))
        self._output_dir = QLineEdit(self)
        self._output_dir.setPlaceholderText("рядом с оригиналом")
        folder_row.addWidget(self._output_dir, 1)
        choose_button = QPushButton("Выбрать папку…", self)
        choose_button.clicked.connect(self._choose_output_dir)
        folder_row.addWidget(choose_button)
        self._open_results_button = QPushButton("Открыть папку с результатами", self)
        self._open_results_button.clicked.connect(self._open_results_folder)
        folder_row.addWidget(self._open_results_button)
        layout.addLayout(folder_row)

        progress_row = QHBoxLayout()
        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setTextVisible(False)
        progress_row.addWidget(self._progress, 1)
        self._status = QLabel("Готов к работе", self)
        progress_row.addWidget(self._status)
        layout.addLayout(progress_row)

        self._bridge.events_ready.connect(self._drain_events)
        self._output_dir.setText(settings.converter_output_dir)
        self._update_sections()

    # -- публичный доступ ----------------------------------------------------

    @property
    def options(self) -> ConverterOptionsWidget:
        """Панель параметров."""
        return self._options

    def parameters_shown(self) -> bool:
        """Показан ли блок параметров.

        Пока файлов нет, блока нет: менять нечего, показывать нечего.
        """
        return not self._options_scroll.isHidden()

    def progress_value(self) -> int:
        """Текущий общий прогресс в процентах."""
        return self._progress.value()

    def row_count(self) -> int:
        """Сколько файлов в списке."""
        return len(self._rows)

    def sources(self) -> list[Path]:
        """Файлы в списке — в порядке показа."""
        return [row.source for row in self._rows]

    def status_text(self) -> str:
        """Текст строки состояния."""
        return self._status.text()

    def row_status(self, index: int) -> str:
        """Состояние файла в строке списка."""
        if 0 <= index < len(self._rows):
            return self._rows[index].status
        return ""

    def result_paths(self) -> list[Path]:
        """Готовые файлы."""
        return [Path(row.output) for row in self._rows if row.output]

    # -- работа со списком ----------------------------------------------------

    def add_paths(self, paths: Iterable[Path]) -> int:
        """Добавить файлы в список. Вернуть, сколько добавлено."""
        added = 0
        for path in paths:
            kind = detect_kind(path)
            if kind is None:
                continue
            if any(row.source == path for row in self._rows):
                continue
            info = MediaInfo(kind=kind, size=_size_of(path))
            self._rows.append(_Row(source=path, kind=kind, info=info))
            self._table.insertRow(self._table.rowCount())
            added += 1
        if added:
            self._render_all()
            self._update_sections()
            self._probe_new_rows()
        return added

    def add_folder(self, folder: Path) -> int:
        """Добавить все файлы из папки. Подпапки не обходятся."""
        if not folder.is_dir():
            return 0
        files = sorted(path for path in folder.iterdir() if path.is_file())
        return self.add_paths(files)

    def remove_selected(self) -> None:
        """Убрать выбранные файлы из списка."""
        rows = sorted({index.row() for index in self._table.selectedIndexes()}, reverse=True)
        for index in rows:
            if 0 <= index < len(self._rows):
                del self._rows[index]
                self._table.removeRow(index)
        self._render_all()
        self._update_sections()

    def clear(self) -> None:
        """Очистить список."""
        self._rows.clear()
        self._table.setRowCount(0)
        self._finished = 0
        self._planned = 0
        self._progress.setValue(0)
        self._status.setText("Готов к работе")
        self._update_sections()

    # -- запуск ---------------------------------------------------------------

    def start(self) -> None:
        """Перевести файлы из списка."""
        if not self._rows:
            self._status.setText("Список пуст")
            return
        ffmpeg_path = find_ffmpeg()
        reserved: set[Path] = set()
        planned = 0
        missing_ffmpeg = False
        for index, row in enumerate(self._rows):
            job_id = self._job_id(index)
            target = self._options.target_for(row.kind)
            row_options = dataclasses.replace(
                self._options.options(row.kind),
                output_dir=self._output_dir_path(),
            )
            if not conversion_supported(row.kind, target.kind):
                row.status = unsupported_reason(row.kind, target.kind)
                row.percent = 0.0
                continue
            output = resolve_output_path(row.source, target, row_options, frozenset(reserved))
            reserved.add(output)
            plan = ConversionPlan(
                source=row.source,
                source_kind=row.kind,
                target=target,
                options=row_options,
                output=output,
                width=row.info.width,
                height=row.info.height,
                duration=row.info.duration,
            )
            needs_ffmpeg = uses_ffmpeg(plan)
            row.status = "в очереди"
            row.output = ""
            row.percent = 0.0
            if needs_ffmpeg and ffmpeg_path is None:
                row.status = "ошибка: ffmpeg не найден"
                missing_ffmpeg = True
                continue
            task = _ConvertTask(
                job_id,
                plan,
                ffmpeg_path,
                self._bridge,
                self._runners,
                self._lock,
                self._engine_threads(),
            )
            self._pool.start(task)
            planned += 1
        self._planned = planned
        self._finished = 0
        self._progress.setValue(0)
        self._render_all()
        if planned == 0:
            self._status.setText("Ни один файл не подходит под выбранный формат")
        elif missing_ffmpeg:
            self._status.setText("ffmpeg не найден")
            self._show_error(
                "ffmpeg не найден",
                "Звук и видео переводит ffmpeg. Установите его через меню «Файл» → «Компоненты».",
            )
        else:
            self._status.setText(f"В работе: {planned}")
        self._options.save_to_settings(self._settings)
        self._settings.converter_output_dir = self._output_dir.text().strip()
        self._settings.save()

    def cancel(self) -> None:
        """Остановить текущие конвертации."""
        with self._lock:
            runners = list(self._runners)
        for runner in runners:
            runner.cancel()
        self._status.setText("Остановлено")

    def shutdown(self) -> None:
        """Остановить всё и дождаться потоков."""
        self.cancel()
        self._pool.waitForDone(5000)

    # -- события --------------------------------------------------------------

    def _drain_events(self) -> None:
        """Перенести накопленные события в GUI-поток и применить их."""
        for event in self._bridge.take_pending():
            self.apply_event(event)

    def apply_event(self, event: ConversionEvent) -> None:
        """Применить событие к строке списка."""
        index = self._ids.get(event.job_id)
        if index is None or index >= len(self._rows):
            return
        row = self._rows[index]
        if event.kind is ConversionEventKind.PROBED and event.info is not None:
            row.info = event.info
        elif event.kind is ConversionEventKind.PROGRESS:
            if event.percent is None:
                # Процентов нет (waifu2x молчит) — показываем, что идёт.
                row.status = "идёт"
            else:
                row.percent = event.percent
                row.status = progress_label(row.percent)
        elif event.kind is ConversionEventKind.DONE:
            row.status = "готово"
            row.percent = 100.0
            row.output = event.output
            self._finished += 1
        elif event.kind is ConversionEventKind.FAILED:
            row.status = f"ошибка: {event.text}" if event.text else "ошибка"
        elif event.kind is ConversionEventKind.CANCELLED:
            row.status = "отменено"
            self._finished += 1
        self._render_row(index)
        self._update_progress()

    def _update_progress(self) -> None:
        """Полоса показывает средний процент по файлам пачки.

        Среднее, а не число готовых: полоса должна двигаться сразу, пока
        идёт первый файл.
        """
        if not self._rows:
            self._progress.setValue(0)
            return
        self._progress.setValue(overall_percent([row.percent for row in self._rows]))
        if self._planned:
            self._status.setText(f"Готово {self._finished} из {self._planned}")

    def _refresh_engines(self) -> None:
        """Обновить, какие движки увеличения можно выбрать.

        Движок без компонента или без Vulkan не поедет — сказать об этом
        надо до, а не после неудачной картинки.
        """
        states: dict[str, str] = {}
        vulkan = vulkan_available()
        for engine_id, engine in ENGINES.items():
            if find_engine_binary(engine) is None:
                states[engine_id] = engine_missing_message(engine)
            elif not vulkan:
                states[engine_id] = vulkan_missing_message()
        self._options.set_engine_states(states)

    def _engine_threads(self) -> int:
        """Сколько потоков отдать одному движку.

        Файлы идут параллельно, а движок берёт все ядра: без деления четыре
        файла мешали бы друг другу вчетверо.
        """
        cores = os.cpu_count() or 1
        parallel = max(1, self._pool.maxThreadCount())
        return max(1, cores // parallel)

    # -- вспомогательное -----------------------------------------------------

    def _job_id(self, index: int) -> str:
        """Идентификатор работы по номеру строки."""
        job_id = f"conv-{index + 1}"
        self._ids[job_id] = index
        return job_id

    def _probe_new_rows(self) -> None:
        """Прочитать свойства добавленных файлов."""
        ffprobe_path = find_ffprobe()
        for index, row in enumerate(self._rows):
            if row.info.width or row.info.duration:
                continue
            job_id = self._job_id(index)
            self._pool.start(_ProbeTask(job_id, row.source, ffprobe_path, self._bridge))

    def _render_all(self) -> None:
        """Перерисовать все строки."""
        for index in range(len(self._rows)):
            self._render_row(index)

    def _update_sections(self) -> None:
        """Показать разделы только для видов файлов, что лежат в списке.

        Пока файлов нет, блока параметров нет вовсе: перед добавлением
        менять нечего, и лишние настройки только путают.
        """
        kinds = {row.kind for row in self._rows}
        self._options.show_kinds(kinds)
        has_files = bool(self._rows)
        self._options_scroll.setVisible(has_files)
        self._hint.setVisible(not has_files)
        self._start_button.setEnabled(has_files)
        self._refresh_engines()

    def _output_dir_path(self) -> Path | None:
        """Папка для результата или None — рядом с оригиналом."""
        text = self._output_dir.text().strip()
        return Path(text) if text else None

    def _choose_output_dir(self) -> None:
        """Выбрать папку для результата."""
        chosen = QFileDialog.getExistingDirectory(self, "Папка для результата")
        if chosen:
            self._output_dir.setText(chosen)

    def _render_row(self, index: int) -> None:
        """Перерисовать строку списка."""
        row = self._rows[index]
        properties = row.info.dimensions_label or row.info.duration_label
        values = (
            row.source.name,
            _KIND_LABELS[row.kind],
            properties,
            _human_size(row.info.size),
            row.output,
            row.status,
        )
        for column, value in enumerate(values):
            item = self._table.item(index, column)
            if item is None:
                item = QTableWidgetItem()
                self._table.setItem(index, column, item)
            item.setText(value)
        file_item = self._table.item(index, 0)
        if file_item is not None:
            file_item.setToolTip(str(row.source))
        self._table.resizeRowsToContents()

    def _on_parameters_toggled(self, expanded: bool) -> None:
        """Параметры свёрнуты или развёрнуты: список получает место."""
        self._options_scroll.setVisible(expanded)

    def _take_metadata(self, kind: MediaKind) -> None:
        """Взять метаданные из исходного файла выбранной строки."""
        source = self._selected_source()
        if source is None:
            self._status.setText("Выберите файл, чтобы взять метаданные")
            return
        values = read_metadata(source, find_ffprobe())
        filled = self._options.set_metadata(kind, values)
        self._status.setText(f"Метаданные взяты из {source.name}: полей заполнено — {filled}")

    def _selected_source(self) -> Path | None:
        """Исходный файл выбранной строки."""
        index = self._table.currentRow()
        if 0 <= index < len(self._rows):
            return self._rows[index].source
        return None

    def _open_results_folder(self) -> None:
        """Открыть папку с результатами."""
        folder = self._results_folder()
        if folder is None:
            self._status.setText("Результатов пока нет")
            return
        open_path(str(folder))

    def _results_folder(self) -> Path | None:
        """Папка с результатами: заданная или общая у готовых файлов."""
        chosen = self._output_dir.text().strip()
        if chosen:
            return Path(chosen)
        results = self.result_paths()
        if not results:
            return None
        parents = {path.parent for path in results}
        if len(parents) == 1:
            return parents.pop()
        return None

    def _choose_files(self) -> None:
        """Выбрать файлы для конвертации."""
        names, _ = QFileDialog.getOpenFileNames(self, "Файлы для конвертации")
        paths = [Path(name) for name in names]
        if paths and self.add_paths(paths) == 0:
            self._status.setText("Подходящих файлов не найдено")

    def _choose_folder(self) -> None:
        """Выбрать папку: конвертируются все файлы в ней."""
        chosen = QFileDialog.getExistingDirectory(self, "Папка с файлами")
        if not chosen:
            return
        if self.add_folder(Path(chosen)) == 0:
            self._status.setText("В папке нет подходящих файлов")

    def _show_error(self, title: str, text: str) -> None:
        """Показать сообщение об ошибке."""
        box = QMessageBox(
            QMessageBox.Icon.Warning,
            title,
            text,
            QMessageBox.StandardButton.Ok,
            self,
        )
        box.open()


def _size_of(path: Path) -> int:
    """Вес файла; 0, если файл недоступен."""
    try:
        return path.stat().st_size
    except OSError:
        return 0
