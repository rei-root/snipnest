"""Действия над настройками: папки сохранения, токены, пути к бинарникам.

Отдельный модуль, чтобы окно не занималось деталями диалогов.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QWidget

from ..settings import Settings
from ..yandex_music_token import verify_token
from .dialogs import (
    CookieSourceDialog,
    TokenDialog,
    YandexMusicTokenDialog,
    choose_directory,
    choose_executable,
)

__all__ = ["SettingsActions"]


class SettingsActions:
    """Операции над настройками, которые зовёт окно."""

    def __init__(
        self,
        parent: QWidget,
        settings: Settings,
        on_status: Callable[[str], None],
        on_destination_changed: Callable[[str], None],
    ) -> None:
        self._parent = parent
        self._settings = settings
        self._on_status = on_status
        self._on_destination_changed = on_destination_changed

    @property
    def settings(self) -> Settings:
        """Настройки приложения."""
        return self._settings

    def choose_destination(self, setting: str = "destination") -> None:
        """Выбрать папку сохранения источника и запомнить её.

        ``setting`` — имя настройки с папкой: у картинок, видео и музыки
        папки свои.
        """
        current = str(getattr(self._settings, setting, ""))
        selected = choose_directory(self._parent, current)
        if selected is None:
            return
        setattr(self._settings, setting, selected)
        self._on_destination_changed(selected)
        self.save()
        self._on_status(f"Папка сохранения: {selected}")

    def edit_token(self) -> None:
        """Ввести и сохранить токен Pinterest."""
        dialog = TokenDialog(self._parent, self._settings.token or "")
        if dialog.exec() != TokenDialog.DialogCode.Accepted:
            return
        token = dialog.token()
        if not token:
            self._on_status("Токен не задан")
            return
        self._settings.set_token(token)
        self._on_status("Токен Pinterest сохранён в системном хранилище")

    def edit_yandex_music_token(self) -> None:
        """Получить токен Яндекс.Музыки, сохранить его и проверить."""
        dialog = YandexMusicTokenDialog(self._parent)
        if dialog.exec() != YandexMusicTokenDialog.DialogCode.Accepted:
            return
        token = dialog.token()
        if not token:
            self._on_status("Токен Яндекс.Музыки не задан")
            return
        try:
            self._settings.set_yandex_music_token(token)
        except Exception as exc:
            self._on_status(f"Не удалось сохранить токен: {exc}")
            return
        saved = self._settings.yandex_music_token or ""
        if not saved:
            self._on_status("Токен не сохранился: хранилище секретов недоступно")
            return
        if verify_token(saved):
            self._on_status("Токен Яндекс.Музыки сохранён и проверен")
        else:
            self._on_status("Токен сохранён, но Яндекс его не принимает")

    def choose_gallery_dl(self) -> None:
        """Указать путь к бинарнику gallery-dl вручную."""
        selected = choose_executable(
            self._parent,
            self._settings.gallery_dl_path,
            "Путь к gallery-dl",
        )
        if selected is None:
            return
        self._settings.gallery_dl_path = selected
        self.save()
        self._on_status(f"Путь к gallery-dl: {selected}")

    def choose_yt_dlp(self) -> None:
        """Указать путь к бинарнику yt-dlp вручную."""
        selected = choose_executable(
            self._parent,
            self._settings.yt_dlp_path,
            "Путь к yt-dlp",
        )
        if selected is None:
            return
        self._settings.yt_dlp_path = selected
        self.save()
        self._on_status(f"Путь к yt-dlp: {selected}")

    def choose_youtube_cookies(self) -> None:
        """Выбрать, откуда yt-dlp берёт cookies для YouTube."""
        dialog = CookieSourceDialog(
            self._parent,
            self._settings.cookies_browser,
            self._settings.cookies_file,
        )
        if dialog.exec() != CookieSourceDialog.DialogCode.Accepted:
            return
        browser, path = dialog.selection()
        self._settings.cookies_browser = browser
        self._settings.cookies_file = path
        self.save()
        if browser:
            self._on_status(f"Cookies YouTube: браузер {browser}")
        elif path:
            self._on_status(f"Cookies YouTube: файл {path}")
        else:
            self._on_status("Cookies YouTube: не использовать")

    def save(self) -> None:
        """Сохранить настройки, не роняя приложение при ошибке записи."""
        try:
            self._settings.save()
        except OSError as exc:
            self._on_status(f"Не удалось сохранить настройки: {exc}")
