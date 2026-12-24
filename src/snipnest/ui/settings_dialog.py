"""Окно настроек: всё в одном месте.

Те же значения, что и в меню «Файл», — собраны здесь: папки сохранения,
токен Pinterest, cookies YouTube, пути к бинарникам, Яндекс.Музыка и тема
окраски.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..settings import Settings
from .settings_actions import SettingsActions
from .theme import THEME_LABELS, THEMES, Theme

__all__ = ["SettingsDialog"]


class SettingsDialog(QDialog):
    """Окно настроек приложения."""

    #: Выбрана тема: окно применяет её и запоминает.
    theme_changed = Signal(object)

    def __init__(
        self,
        settings: Settings,
        actions: SettingsActions,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.setModal(True)
        self.resize(560, 420)
        self._settings = settings
        self._actions = actions

        layout = QVBoxLayout(self)
        layout.addWidget(self._build_appearance())
        layout.addWidget(self._build_downloads())
        layout.addWidget(self._build_yandex_music())
        layout.addWidget(self._build_converter())

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=self)
        close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        if close_button is not None:
            close_button.setText("Закрыть")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.refresh()

    # -- разделы -----------------------------------------------------------

    def _build_appearance(self) -> QGroupBox:
        """Раздел «Внешний вид»: тема окраски."""
        box = QGroupBox("Внешний вид", self)
        row = QHBoxLayout(box)
        row.addWidget(QLabel("Тема:", box))

        self.theme_combo = QComboBox(box)
        for theme in THEMES:
            self.theme_combo.addItem(THEME_LABELS[theme], theme.value)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_selected)
        row.addWidget(self.theme_combo, 1)
        return box

    def _build_downloads(self) -> QGroupBox:
        """Раздел «Загрузка»: папки, токен, cookies и пути к бинарникам."""
        box = QGroupBox("Загрузка", self)
        layout = QVBoxLayout(box)

        self.destination_edit = QLineEdit(box)
        self.destination_edit.setReadOnly(True)
        destination_row = QHBoxLayout()
        destination_row.addWidget(QLabel("Папка для картинок:", box))
        destination_row.addWidget(self.destination_edit, 1)
        self.destination_button = QPushButton("Выбрать папку…", box)
        self.destination_button.clicked.connect(self._on_destination)
        destination_row.addWidget(self.destination_button)
        layout.addLayout(destination_row)

        self.videos_edit = QLineEdit(box)
        self.videos_edit.setReadOnly(True)
        videos_row = QHBoxLayout()
        videos_row.addWidget(QLabel("Папка для видео:", box))
        videos_row.addWidget(self.videos_edit, 1)
        self.videos_button = QPushButton("Выбрать папку…", box)
        self.videos_button.clicked.connect(self._on_videos_destination)
        videos_row.addWidget(self.videos_button)
        layout.addLayout(videos_row)

        self.music_edit = QLineEdit(box)
        self.music_edit.setReadOnly(True)
        music_row = QHBoxLayout()
        music_row.addWidget(QLabel("Папка для музыки:", box))
        music_row.addWidget(self.music_edit, 1)
        self.music_button = QPushButton("Выбрать папку…", box)
        self.music_button.clicked.connect(self._on_music_destination)
        music_row.addWidget(self.music_button)
        layout.addLayout(music_row)

        token_row = QHBoxLayout()
        token_row.addWidget(QLabel("Токен Pinterest:", box))
        self.token_status = QLabel("", box)
        token_row.addWidget(self.token_status, 1)
        self.token_button = QPushButton("Задать токен…", box)
        self.token_button.clicked.connect(self._on_token)
        token_row.addWidget(self.token_button)
        layout.addLayout(token_row)

        cookies_row = QHBoxLayout()
        cookies_row.addWidget(QLabel("Cookies YouTube:", box))
        self.cookies_status = QLabel("", box)
        cookies_row.addWidget(self.cookies_status, 1)
        self.cookies_button = QPushButton("Выбрать источник…", box)
        self.cookies_button.clicked.connect(self._on_cookies)
        cookies_row.addWidget(self.cookies_button)
        layout.addLayout(cookies_row)

        self.gallery_dl_edit = QLineEdit(box)
        self.gallery_dl_edit.setReadOnly(True)
        gallery_row = QHBoxLayout()
        gallery_row.addWidget(QLabel("Путь к gallery-dl:", box))
        gallery_row.addWidget(self.gallery_dl_edit, 1)
        self.gallery_dl_button = QPushButton("Выбрать…", box)
        self.gallery_dl_button.clicked.connect(self._on_gallery_dl)
        gallery_row.addWidget(self.gallery_dl_button)
        layout.addLayout(gallery_row)

        self.yt_dlp_edit = QLineEdit(box)
        self.yt_dlp_edit.setReadOnly(True)
        yt_dlp_row = QHBoxLayout()
        yt_dlp_row.addWidget(QLabel("Путь к yt-dlp:", box))
        yt_dlp_row.addWidget(self.yt_dlp_edit, 1)
        self.yt_dlp_button = QPushButton("Выбрать…", box)
        self.yt_dlp_button.clicked.connect(self._on_yt_dlp)
        yt_dlp_row.addWidget(self.yt_dlp_button)
        layout.addLayout(yt_dlp_row)

        return box

    def _build_yandex_music(self) -> QGroupBox:
        """Раздел «Яндекс.Музыка»: токен, имя файла, обложка и текст песни."""
        box = QGroupBox("Яндекс.Музыка", self)
        layout = QVBoxLayout(box)

        token_row = QHBoxLayout()
        token_row.addWidget(QLabel("Токен Яндекс.Музыки:", box))
        self.music_token_status = QLabel("", box)
        token_row.addWidget(self.music_token_status, 1)
        self.music_token_button = QPushButton("Получить токен…", box)
        self.music_token_button.clicked.connect(self._on_music_token)
        token_row.addWidget(self.music_token_button)
        layout.addLayout(token_row)

        name_label = QLabel("Имя файла:", box)
        layout.addWidget(name_label)
        name_row = QHBoxLayout()
        self.music_name_artist = QCheckBox("Исполнитель", box)
        self.music_name_title = QCheckBox("Название", box)
        self.music_name_album = QCheckBox("Альбом", box)
        self.music_name_track_number = QCheckBox("Номер трека", box)
        for check in (
            self.music_name_artist,
            self.music_name_title,
            self.music_name_album,
            self.music_name_track_number,
        ):
            check.toggled.connect(self._on_music_option_changed)
            name_row.addWidget(check)
        name_row.addStretch(1)
        layout.addLayout(name_row)

        self.music_cover = QCheckBox("Включать обложку", box)
        self.music_cover.toggled.connect(self._on_music_option_changed)
        layout.addWidget(self.music_cover)

        self.music_lyrics = QCheckBox("Включать текст песни", box)
        self.music_lyrics.toggled.connect(self._on_music_option_changed)
        layout.addWidget(self.music_lyrics)

        hint = QLabel(
            "Каждая часть имени — отдельный переключатель: что отмечено, то и "
            "попадёт в имя файла. Части соединяются через « - ».",
            box,
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return box

    def _build_converter(self) -> QGroupBox:
        """Раздел «Конвертер»: сколько файлов переводить одновременно."""
        box = QGroupBox("Конвертер", self)
        layout = QVBoxLayout(box)

        row = QHBoxLayout()
        row.addWidget(QLabel("Файлов одновременно:", box))
        self.parallel_slider = QSlider(Qt.Orientation.Horizontal, box)
        self.parallel_slider.setRange(1, 64)
        self.parallel_slider.setValue(self._settings.converter_parallel)
        self.parallel_slider.valueChanged.connect(self._on_parallel_changed)
        row.addWidget(self.parallel_slider, 1)
        self.parallel_label = QLabel("", box)
        row.addWidget(self.parallel_label)
        layout.addLayout(row)

        hint = QLabel(
            "Сколько файлов переводить одновременно: больше — быстрее, но компьютер "
            "занят сильнее. По умолчанию — по числу ядер процессора.",
            box,
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return box

    # -- действия ----------------------------------------------------------

    def refresh(self) -> None:
        """Показать текущие значения настроек."""
        theme = Theme.parse(self._settings.theme)
        index = self.theme_combo.findData(theme.value)
        if index >= 0:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(index)
            self.theme_combo.blockSignals(False)

        self.destination_edit.setText(self._settings.destination)
        self.videos_edit.setText(self._settings.videos_destination)
        self.music_edit.setText(self._settings.music_destination)
        self.token_status.setText("задан" if self._settings.token else "не задан")
        self.cookies_status.setText(self._settings.cookies_browser or self._settings.cookies_file)
        self.gallery_dl_edit.setText(self._settings.gallery_dl_path)
        self.yt_dlp_edit.setText(self._settings.yt_dlp_path)
        self.music_token_status.setText(
            "задан" if self._settings.yandex_music_token else "не задан"
        )
        self.music_name_artist.setChecked(self._settings.music_name_artist)
        self.music_name_title.setChecked(self._settings.music_name_title)
        self.music_name_album.setChecked(self._settings.music_name_album)
        self.music_name_track_number.setChecked(self._settings.music_name_track_number)
        self.music_cover.setChecked(self._settings.music_cover)
        self.music_lyrics.setChecked(self._settings.music_lyrics)
        self.parallel_slider.setValue(self._settings.converter_parallel)
        self.parallel_label.setText(str(self._settings.converter_parallel))

    def _on_parallel_changed(self, value: int) -> None:
        """Сколько файлов переводить одновременно."""
        self._settings.converter_parallel = value
        self.parallel_label.setText(str(value))
        self._actions.save()

    def _on_theme_selected(self, _index: int) -> None:
        """Выбрана тема: сообщаем окну."""
        value = self.theme_combo.currentData()
        theme = Theme.parse(str(value))
        self.theme_changed.emit(theme)

    def _on_destination(self) -> None:
        """Выбрать папку сохранения."""
        self._actions.choose_destination()
        self.refresh()

    def _on_videos_destination(self) -> None:
        """Выбрать папку для видео."""
        self._actions.choose_destination("videos_destination")
        self.refresh()

    def _on_music_destination(self) -> None:
        """Выбрать папку для музыки."""
        self._actions.choose_destination("music_destination")
        self.refresh()

    def _on_music_token(self) -> None:
        """Получить токен Яндекс.Музыки."""
        self._actions.edit_yandex_music_token()
        self.refresh()

    def _on_music_option_changed(self) -> None:
        """Владелец поменял состав имени файла или обложку: запомнить."""
        self._settings.music_name_artist = self.music_name_artist.isChecked()
        self._settings.music_name_title = self.music_name_title.isChecked()
        self._settings.music_name_album = self.music_name_album.isChecked()
        self._settings.music_name_track_number = self.music_name_track_number.isChecked()
        self._settings.music_cover = self.music_cover.isChecked()
        self._settings.music_lyrics = self.music_lyrics.isChecked()
        self._actions.save()

    def _on_token(self) -> None:
        """Задать токен Pinterest."""
        self._actions.edit_token()
        self.refresh()

    def _on_cookies(self) -> None:
        """Выбрать источник cookies для YouTube."""
        self._actions.choose_youtube_cookies()
        self.refresh()

    def _on_gallery_dl(self) -> None:
        """Указать путь к gallery-dl."""
        self._actions.choose_gallery_dl()
        self.refresh()

    def _on_yt_dlp(self) -> None:
        """Указать путь к yt-dlp."""
        self._actions.choose_yt_dlp()
        self.refresh()
