"""Главное окно приложения.

Сверху — строка меню и шапка с символом приложения, поле ссылки, папка
сохранения и выбор формата. Ниже — список загрузок, прогресс-бар, статус и
сворачиваемый лог.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..branding import app_icon
from ..components.catalog import GALLERY_DL, YT_DLP, ComponentKind
from ..components.finder import find_component
from ..components.installer import ComponentInstaller
from ..components.state import ComponentState
from ..formats import FormatKind, SaveFormat
from ..jobs import DownloadJob, JobEvent, JobEventKind, JobState
from ..settings import Settings, parse_splitter_sizes
from ..sources import DownloadSource, SourceKind, SourceRegistry
from .about import AboutDialog
from .bridge import JobEventBridge
from .components_dialog import ComponentsDialog
from .components_status import component_status
from .controller import JobController
from .controls import TopControls
from .converter_panel import ConverterPanel
from .dnd import DropTargetMixin
from .files import open_path
from .format_selector import FormatSelector
from .imaging import convert_image
from .link_edit import split_links
from .link_preview import describe_link
from .logarea import LogArea
from .logbuffer import short_link
from .menus import AppMenuBar
from .models import JobRow, plural_downloads
from .notifier import Notifier
from .panel import JobsPanel
from .presenter import EventPresenter
from .progress import summarize_progress
from .settings_actions import SettingsActions
from .settings_dialog import SettingsDialog
from .theme import Theme, apply_theme

__all__ = ["MainWindow"]


def _format_kind_for(source: DownloadSource | None) -> FormatKind:
    """Какой список форматов показать для источника.

    Картинка — свои форматы, видео — свои, музыка — форматы звука.
    """
    if source is None:
        return FormatKind.IMAGE
    if source.kind is SourceKind.YOUTUBE:
        return FormatKind.VIDEO
    if source.kind is SourceKind.YANDEX_MUSIC:
        return FormatKind.AUDIO
    return FormatKind.IMAGE


#: Настройка с папкой для каждого источника.
_DESTINATION_SETTINGS: dict[SourceKind, str] = {
    SourceKind.PINTEREST: "destination",
    SourceKind.YOUTUBE: "videos_destination",
    SourceKind.YANDEX_MUSIC: "music_destination",
}


class MainWindow(DropTargetMixin, QMainWindow):
    """Окно приложения: меню, ссылка, загрузки, прогресс, статус, лог."""

    def __init__(
        self,
        settings: Settings | None = None,
        registry: SourceRegistry | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Snipnest")
        self.setAcceptDrops(True)
        self.resize(940, 700)

        self._settings = settings if settings is not None else Settings()
        self._registry = registry if registry is not None else SourceRegistry()
        self._bridge = JobEventBridge(self)
        self._counter = 0
        self._source_kind = SourceKind.PINTEREST
        self._controller = JobController(self._bridge, self)
        self._actions = SettingsActions(
            self,
            self._settings,
            self._set_status,
            self._on_destination_changed,
        )

        apply_theme(Theme.parse(self._settings.theme))
        self.setWindowIcon(app_icon())

        self._build_ui()
        self._presenter = EventPresenter(self._set_status, self._append_log)
        self._build_menu()
        self._connect_signals()
        self._controls.destination_edit.setText(self._settings.destination)
        self._controls.format_selector.set_choices(
            image_id=self._settings.image_format,
            video_id=self._settings.video_format,
            audio_id=self._settings.audio_format,
            music_id=self._settings.music_format,
        )
        self._update_format_choices("")
        self._menu.set_theme(Theme.parse(self._settings.theme))
        self._build_shortcuts()
        self._notifier = Notifier(app_icon(), self)
        self._restore_window_state()
        self._check_destination()
        self._update_components_status()
        self._update_aggregate_progress()

    # -- построение интерфейса --------------------------------------------

    def _build_ui(self) -> None:
        downloads = QWidget(self)
        root = QVBoxLayout(downloads)

        self._controls = TopControls(downloads)
        root.addWidget(self._controls)

        splitter = QSplitter(self)
        self._splitter = splitter
        self._panel = JobsPanel(
            self._cancel_job,
            self._retry_job,
            splitter,
            on_cancel_all=self._cancel_all,
            on_retry_failed=self._retry_failed,
            on_open_folder=self._open_folder,
            on_message=self._set_status,
            on_cookies=self._actions.choose_youtube_cookies,
            on_show_log=self._show_log,
            on_components=self.show_component_wizard,
        )
        splitter.addWidget(self._panel)
        self._log = LogArea(splitter)
        splitter.addWidget(self._log)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        root.addWidget(self._build_status_row())

        self._tabs = QTabWidget(self)
        self._downloads = downloads
        self._tabs.addTab(downloads, "Загрузки")
        self._converter = ConverterPanel(self._settings, self)
        self._tabs.addTab(self._converter, "Конвертер")
        self.setCentralWidget(self._tabs)

    def _build_menu(self) -> None:
        """Строка меню: настройки, тема, лог и справка."""
        self._menu = AppMenuBar(
            self,
            on_destination=self._on_choose_destination,
            on_settings=self.show_settings,
            on_token=self._actions.edit_token,
            on_cookies=self._actions.choose_youtube_cookies,
            on_gallery_dl=self._actions.choose_gallery_dl,
            on_yt_dlp=self._actions.choose_yt_dlp,
            on_components=self.show_component_wizard,
            on_exit=self._on_exit,
            on_theme=self.set_theme,
            on_log_toggled=self._on_log_toggled,
            on_about=self.show_about,
        )
        self.setMenuBar(self._menu)

    def _build_status_row(self) -> QWidget:
        box = QWidget(self)
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)

        self._progress_bar = QProgressBar(box)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(True)
        self._progress_bar.setFormat("Загрузок нет")
        layout.addWidget(self._progress_bar, 1)

        self._status_label = QLabel("Готов к работе", box)
        layout.addWidget(self._status_label)
        return box

    def _connect_signals(self) -> None:
        self._controls.download_button.clicked.connect(self._on_download_clicked)
        self._controls.link_edit.returnPressed.connect(self._on_link_returned)
        self._controls.link_edit.links_pasted.connect(self._on_links_pasted)
        self._controls.choose_destination_button.clicked.connect(self._on_choose_destination)
        self._controls.choose_destination_warning_button.clicked.connect(
            self._on_choose_destination
        )
        self._controls.open_destination_button.clicked.connect(self._open_destination_folder)
        self._log.toggle_button.toggled.connect(self._on_log_button_toggled)
        self._panel.selection_changed.connect(self._on_panel_selection_changed)
        self._bridge.events_ready.connect(self._drain_events)
        self._controls.link_edit.textChanged.connect(self._on_link_changed)
        self._controls.format_selector.changed.connect(self._on_format_changed)

    def _build_shortcuts(self) -> None:
        """Горячие клавиши окна.

        Контекст — окно: сочетания работают, где бы внутри окна ни стоял
        фокус.
        """
        self._shortcuts: list[QShortcut] = []
        for sequence, handler in (
            (QKeySequence("Ctrl+Return"), self._on_download_clicked),
            (QKeySequence("Ctrl+L"), self._focus_link_field),
            (QKeySequence("Ctrl+O"), self._on_choose_destination),
            (QKeySequence("Ctrl+R"), self._retry_selected),
            (QKeySequence("Esc"), self._on_escape),
        ):
            shortcut = QShortcut(sequence, self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    # -- тема ---------------------------------------------------------------

    def set_theme(self, theme: Theme) -> None:
        """Сменить тему окраски: применить, запомнить, обновить символ."""
        apply_theme(theme)
        self._settings.theme = theme.value
        self._actions.save()
        self._controls.refresh_header()
        self._menu.set_theme(theme)

    # -- окна ---------------------------------------------------------------

    def show_settings(self) -> None:
        """Открыть окно настроек."""
        dialog = SettingsDialog(self._settings, self._actions, self)
        dialog.theme_changed.connect(self.set_theme)
        dialog.exec()

    def show_about(self) -> None:
        """Открыть окно «О программе»."""
        AboutDialog(self).exec()

    def _on_exit(self) -> None:
        """Пункт меню «Выход»: закрыть окно."""
        self.close()

    def _on_panel_selection_changed(self, job_id: object) -> None:
        """Выбрана другая загрузка: лог покажет её строки."""
        selected = str(job_id) if isinstance(job_id, str) and job_id else None
        self._log.set_selected_job(selected)

    def _on_log_toggled(self, visible: bool) -> None:
        """Пункт меню «Показать лог»: показать или свернуть область лога."""
        if self._log.expanded == visible:
            return
        self._log.set_expanded(visible)
        self._log.toggle_button.setChecked(visible)

    def _on_log_button_toggled(self, expanded: bool) -> None:
        """Кнопка лога: показать или свернуть область лога."""
        self._log.set_expanded(expanded)
        self._menu.set_log_visible(expanded)

    # -- публичный доступ для тестов и проверок ----------------------------

    @property
    def settings(self) -> Settings:
        """Настройки приложения."""
        return self._settings

    @property
    def link_text(self) -> str:
        """Текст в поле ссылки."""
        return self._controls.link_text

    @link_text.setter
    def link_text(self, value: str) -> None:
        self._controls.link_text = value

    @property
    def destination_text(self) -> str:
        """Текущая папка сохранения."""
        return self._controls.destination_text

    @property
    def status_text(self) -> str:
        """Текст в строке статуса."""
        return self._status_label.text()

    @property
    def log_text(self) -> str:
        """Видимый лог: все строки или строки выбранной загрузки."""
        return self._log.text

    @property
    def progress_value(self) -> int:
        """Текущее значение общего прогресс-бара."""
        return self._progress_bar.value()

    @property
    def format_selector(self) -> FormatSelector:
        """Выбор формата сохранения."""
        return self._controls.format_selector

    @property
    def converter(self) -> ConverterPanel:
        """Вкладка конвертера."""
        return self._converter

    @property
    def tabs(self) -> QTabWidget:
        """Переключатель вкладок окна."""
        return self._tabs

    def row_for(self, job_id: str) -> JobRow | None:
        """Строка загрузки по идентификатору."""
        return self._panel.row_for(job_id)

    def job_ids(self) -> list[str]:
        """Идентификаторы загрузок в списке."""
        return self._panel.job_ids()

    # -- обработка пользователя --------------------------------------------

    def _on_download_clicked(self) -> None:
        """Поставить ссылки из поля в очередь и запустить их."""
        links = split_links(self._controls.link_text)
        if not links:
            self._set_status("Введите ссылку")
            return
        queued = self._queue_links(links)
        if queued:
            self._controls.link_text = ""

    def _on_link_returned(self) -> None:
        """Enter в поле ссылки — поставить ссылки в очередь.

        Если поле уже пусто, значит ссылки ушли в очередь по Ctrl+Enter:
        молча выходим, чтобы не перебить сообщение о постановке в очередь.
        """
        if not split_links(self._controls.link_text):
            return
        self._on_download_clicked()

    def _on_links_pasted(self, links: list[str]) -> None:
        """Вставлено сразу несколько ссылок — каждую в очередь."""
        self._queue_links(links)

    def _queue_links(self, links: list[str]) -> int:
        """Поставить каждую ссылку в очередь. Вернуть, сколько поставили."""
        queued = 0
        for url in links:
            if self._queue_one(url):
                queued += 1
        if queued > 1:
            self._set_status(f"Добавлено {plural_downloads(queued)}")
        elif queued == 1:
            self._set_status(f"Загрузка поставлена в очередь: {links[0]}")
        return queued

    def _queue_one(self, url: str) -> bool:
        """Поставить одну ссылку в очередь. False, если ссылка не годится."""
        source = self._registry.find(url)
        if source is None:
            self._set_status(
                "Ссылка не распознана: поддерживаются Pinterest, YouTube и Яндекс.Музыка"
            )
            self._show_error(
                "Непонятная ссылка",
                f"Приложение не умеет работать со ссылкой:\n{url}\n"
                "Поддерживаются ссылки Pinterest, YouTube и Яндекс.Музыка.",
            )
            return False

        missing = source.missing_binary_message(self._settings)
        if missing is not None:
            self._set_status(f"{source.binary.name} не найден")
            self._show_error("Бинарник не найден", missing)
            return False

        job = self._build_job(self._next_job_id(), url, self.format_selector.selected_format())
        self._controller.add(job)
        self._panel.add_job(job)
        self._controller.start(job)
        return True

    # -- работа с загрузками ------------------------------------------------

    def _next_job_id(self) -> str:
        """Идентификатор следующей загрузки."""
        self._counter += 1
        return f"job-{self._counter}"

    def _build_job(self, job_id: str, url: str, save_format: SaveFormat) -> DownloadJob:
        """Собрать загрузку через слой источников."""
        source = self._registry.find(url)
        if source is None:
            raise ValueError(f"источник для ссылки не найден: {url}")
        return source.build_job(
            job_id,
            url,
            source.destination(self._settings),
            self._settings,
            self._controller.post_event,
            save_format=save_format,
            converter=convert_image,
        )

    # -- выбор формата ------------------------------------------------------

    def _on_link_changed(self, text: str) -> None:
        """Ссылка изменилась: форматы и превью под неё."""
        self._update_format_choices(text)
        self._update_link_preview(text)

    def _update_link_preview(self, text: str) -> None:
        """Плашка под полем: вид источника и ожидаемое имя файла."""
        url = text.strip()
        if not url:
            self._controls.set_link_preview("")
            return
        self._controls.set_link_preview(describe_link(url, self._registry))

    def _update_format_choices(self, text: str) -> None:
        """Показать форматы для того, что в поле ссылки.

        Формат выбирают после того, как вставили и распознали ссылку: до
        этого список неактивен — и спин с причиной, чтобы гаснущий список
        не выглядел поломкой.
        """
        url = text.strip()
        source = self._registry.find(url) if url else None
        self._source_kind = source.kind if source is not None else SourceKind.PINTEREST
        self._controls.format_selector.set_kind(_format_kind_for(source))
        self._controls.format_selector.setEnabled(source is not None)
        self._controls.format_selector.set_reason(self._format_reason(url, source is not None))
        self._show_destination()

    def _format_reason(self, url: str, recognized: bool) -> str:
        """Почему список форматов недоступен."""
        if recognized:
            return ""
        if not url:
            return "Сначала вставьте ссылку"
        return "Ссылка не распознана: поддерживаются Pinterest, YouTube и Яндекс.Музыка"

    def _on_format_changed(self) -> None:
        """Владелец сменил формат: запомним выбор."""
        selector = self._controls.format_selector
        self._settings.image_format = selector.image_id
        self._settings.video_format = selector.video_id
        self._settings.audio_format = selector.audio_id
        self._settings.music_format = selector.music_id
        self._settings.save()

    def _drain_events(self) -> None:
        """Перенести накопленные события в GUI-поток и применить их."""
        for event in self._bridge.take_pending():
            self._apply_event(event)

    def _apply_event(self, event: JobEvent) -> None:
        """Применить событие к интерфейсу."""
        row = self._panel.row_for(event.job_id)
        if row is None:
            return
        self._presenter.apply(row, event)
        self._panel.update_row(event.job_id)
        self._update_aggregate_progress()
        if event.kind is JobEventKind.STATE_CHANGED and event.state is JobState.DONE:
            self._notify_finished(row)

    def _update_aggregate_progress(self) -> None:
        """Общий прогресс: сколько завершено и средний процент."""
        summary = summarize_progress(self._panel.rows())
        self._progress_bar.setValue(summary.average)
        self._progress_bar.setFormat(summary.label)
        self._notifier.set_active(self._panel.active_count())

    def _notify_finished(self, row: JobRow) -> None:
        """Загрузка завершена: сообщить системным уведомлением."""
        result = row.result_label or "Файлы скачаны"
        self._notifier.notify("Загрузка завершена", f"{row.url} — {result}")

    def _show_log(self) -> None:
        """Показать область лога."""
        self._on_log_toggled(True)

    def _cancel_job(self, job_id: str) -> None:
        """Остановить выбранную загрузку."""
        if self._controller.cancel(job_id):
            self._panel.update_row(job_id)
            self._set_status("Загрузка остановлена")

    def _retry_job(self, job_id: str) -> None:
        """Повторить загрузку после ошибки или отмены."""
        if self._controller.retry(job_id):
            self._panel.update_row(job_id)
            self._set_status("Загрузка повторена")

    def _cancel_all(self, job_ids: list[str]) -> None:
        """Остановить все загрузки, которые ещё можно остановить."""
        stopped = 0
        for job_id in job_ids:
            if self._controller.cancel(job_id):
                self._panel.update_row(job_id)
                stopped += 1
        if stopped:
            self._set_status(f"Остановлено загрузок: {stopped}")

    def _retry_failed(self, job_ids: list[str]) -> None:
        """Повторить упавшие и отменённые загрузки."""
        repeated = 0
        for job_id in job_ids:
            if self._controller.retry(job_id):
                self._panel.update_row(job_id)
                repeated += 1
        if repeated:
            self._set_status(f"Повторено загрузок: {repeated}")

    def _retry_selected(self) -> None:
        """Повторить выбранную загрузку (Ctrl+R)."""
        job_id = self._panel.selected_job_id()
        if job_id is not None:
            self._retry_job(job_id)

    def _focus_link_field(self) -> None:
        """Поставить фокус в поле ссылки и выделить его содержимое (Ctrl+L)."""
        self._controls.link_edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._controls.link_edit.selectAll()

    def _on_escape(self) -> None:
        """Esc: свернуть развёрнутый лог, иначе очистить поле ссылки.

        Загрузку Esc не отменяет: отмена идёт кнопкой «Остановить» — одно
        случайное нажатие не должно рвать идущую загрузку.
        """
        if self._log.expanded:
            self._on_log_toggled(False)
            return
        self._controls.link_text = ""

    def _open_folder(self, destination: str) -> None:
        """Открыть папку сохранения."""
        folder = destination or self._settings.destination
        if not folder:
            return
        open_path(folder)
        self._set_status(f"Открыта папка: {folder}")

    # -- вспомогательное ----------------------------------------------------

    def _append_log(self, text: str, job_id: str) -> None:
        """Дописать строку в лог: с пометкой, чья это строка."""
        row = self._panel.row_for(job_id)
        label = short_link(row.url) if row is not None else ""
        self._log.append(text, job_id=job_id, label=label)

    def _set_status(self, text: str) -> None:
        """Обновить строку статуса."""
        self._status_label.setText(text)

    def _show_error(self, title: str, text: str) -> None:
        """Показать сообщение об ошибке.

        Окно неблокирующее: приложение продолжает работать, пока
        сообщение висит на экране.
        """
        box = QMessageBox(
            QMessageBox.Icon.Warning,
            title,
            text,
            QMessageBox.StandardButton.Ok,
            self,
        )
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.open()

    def _on_destination_changed(self, destination: str) -> None:
        """Папка сохранения изменилась: показать её и проверить."""
        self._controls.destination_edit.setText(destination)
        self._check_destination()

    def _on_choose_destination(self) -> None:
        """Выбрать папку для того источника, который в поле ссылки."""
        self._actions.choose_destination(_DESTINATION_SETTINGS[self._source_kind])

    def _show_destination(self) -> None:
        """Показать папку того источника, который в поле ссылки."""
        setting = _DESTINATION_SETTINGS[self._source_kind]
        destination = str(getattr(self._settings, setting, ""))
        self._controls.destination_edit.setText(destination)
        self._check_destination()

    def _check_destination(self) -> None:
        """Проверить папку сохранения: есть ли она."""
        destination = self._controls.destination_text
        if destination and not Path(destination).is_dir():
            self._controls.set_destination_warning(f"Папка сохранения не найдена: {destination}")
            return
        self._controls.set_destination_warning("")

    def _open_destination_folder(self) -> None:
        """Открыть папку сохранения."""
        self._open_folder(self._controls.destination_text)

    def _update_components_status(self) -> None:
        """Показать в главном окне, каких компонентов не хватает."""
        text, missing = component_status(self._settings, self._registry)
        self._panel.set_components_status(text, missing)

    # -- компоненты ---------------------------------------------------------

    def show_component_wizard(self) -> None:
        """Показать мастер установки компонентов.

        После мастера пути к установленным компонентам попадают в настройки,
        а отметка «мастер уже показывали» сохраняется: при следующем запуске
        он не появится сам.
        """
        dialog = ComponentsDialog(self, installer=ComponentInstaller())
        dialog.exec()
        self._apply_installed_components()
        state = ComponentState()
        state.mark_wizard_done()
        state.save()

    def show_component_wizard_if_needed(self) -> None:
        """Показать мастер при первом запуске."""
        if ComponentState().wizard_done:
            return
        self.show_component_wizard()

    def _apply_installed_components(self) -> None:
        """Прописать пути к установленным компонентам в настройки.

        Путь, заданный человеком руками, не перетирается: мастер дописывает
        только пустые.
        """
        changed = False
        for spec, setting in (
            (GALLERY_DL, "gallery_dl_path"),
            (YT_DLP, "yt_dlp_path"),
        ):
            if getattr(self._settings, setting):
                continue
            location = find_component(spec)
            if location is None:
                continue
            path = location.path
            if spec.kind is ComponentKind.PIP:
                path = path.parent / "bin" / spec.binary
            if not path.is_file():
                continue
            setattr(self._settings, setting, str(path))
            changed = True
        if changed:
            self._settings.save()

    # -- drag and drop ------------------------------------------------------

    def _accept_dropped_link(self, url: str) -> None:
        """Ссылка, перетащенная из браузера, попала в поле.

        Окно переключается на вкладку «Загрузки» — иначе ссылка, брошенная на
        вкладке «Конвертер», выглядит как «ничего не произошло».
        """
        self._tabs.setCurrentIndex(self._tabs.indexOf(self._downloads))
        self._controls.link_text = url
        self._controls.link_edit.setFocus(Qt.FocusReason.OtherFocusReason)
        self._controls.link_edit.selectAll()
        self._set_status("Ссылка вставлена")

    def _accept_dropped_files(self, paths: list[Path]) -> None:
        """Файлы, перетащенные в окно, попали в конвертер."""
        added = self._converter.add_paths(paths)
        self._tabs.setCurrentIndex(self._tabs.indexOf(self._converter))
        if added:
            self._set_status(f"Добавлено файлов: {added}")
        else:
            self._set_status("Подходящих файлов не найдено")

    def closeEvent(self, event: QCloseEvent) -> None:
        """Спросить об активных загрузках и закрыть окно.

        Иначе висящий поток QThread роняет приложение при выходе.

        Спрашиваем только видимое окно: закрытие невидимого окна (например,
        при выходе из приложения) молча отменяет загрузки.
        """
        if self.isVisible() and self._has_active_jobs() and not self._confirm_close():
            event.ignore()
            return
        self._save_window_state()
        self.shutdown()
        super().closeEvent(event)

    def _has_active_jobs(self) -> bool:
        """Есть ли загрузки, которые ещё идут или стоят в очереди."""
        return self._panel.active_count() > 0

    def _confirm_close(self) -> bool:
        """Спросить владельца, закрывать ли приложение. True — закрывать."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Загрузки ещё идут")
        box.setText("Загрузки ещё идут — закрыть приложение?")
        close_button = box.addButton("Закрыть", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is close_button

    def _restore_window_state(self) -> None:
        """Вернуть окно к тому виду, в каком его оставили."""
        self.resize(self._settings.window_width, self._settings.window_height)
        if self._settings.window_x >= 0 and self._settings.window_y >= 0:
            self.move(self._settings.window_x, self._settings.window_y)
        if not self._settings.log_expanded:
            self._log.set_expanded(False)
            self._log.toggle_button.setChecked(False)
            self._menu.set_log_visible(False)

    def showEvent(self, event: QShowEvent) -> None:
        """Окно показано: вернуть сохранённые пропорции панелей.

        Пропорции применяются только у показанного окна: у скрытого сплиттера
        нет размера, и разметка всё равно пересчитает её по-своему.
        """
        super().showEvent(event)
        sizes = parse_splitter_sizes(self._settings.splitter_sizes)
        if sizes:
            self._splitter.setSizes(sizes)

    def _save_window_state(self) -> None:
        """Запомнить размер, положение, пропорции сплиттера и состояние лога."""
        self._settings.window_width = self.width()
        self._settings.window_height = self.height()
        self._settings.window_x = self.x()
        self._settings.window_y = self.y()
        if self.isVisible():
            self._settings.splitter_sizes = ",".join(str(size) for size in self._splitter.sizes())
        self._settings.log_expanded = self._log.expanded
        self._actions.save()

    def shutdown(self) -> None:
        """Остановить все загрузки и дождаться потоков."""
        self._controller.shutdown()
        self._converter.shutdown()
